from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Expense


User = get_user_model()


class ExpenseOwnershipTests(APITestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(
            username="user_a",
            password="safe-password-123",
        )
        self.user_b = User.objects.create_user(
            username="user_b",
            password="safe-password-123",
        )

        self.expense_a = Expense.objects.create(
            owner=self.user_a,
            title="User A expense",
            amount="50.00",
        )

    def test_list_returns_only_current_users_expenses(self):
        Expense.objects.create(
            owner=self.user_b,
            title="User B expense",
            amount="75.00",
        )

        self.client.force_authenticate(user=self.user_a)
        response = self.client.get(reverse("expense-list"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["title"], "User A expense")

    def test_user_cannot_retrieve_another_users_expense(self):
        self.client.force_authenticate(user=self.user_b)
        url = reverse("expense-detail", args=[self.expense_a.id])

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_user_cannot_update_another_users_expense(self):
        self.client.force_authenticate(user=self.user_b)
        url = reverse("expense-detail", args=[self.expense_a.id])

        response = self.client.patch(url, {"amount": "999.00"})

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        self.expense_a.refresh_from_db()
        self.assertEqual(str(self.expense_a.amount), "50.00")

    def test_user_cannot_delete_another_users_expense(self):
        self.client.force_authenticate(user=self.user_b)
        url = reverse("expense-detail", args=[self.expense_a.id])

        response = self.client.delete(url)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(Expense.objects.filter(id=self.expense_a.id).exists())

    def test_new_expense_is_owned_by_logged_in_user(self):
        self.client.force_authenticate(user=self.user_a)

        response = self.client.post(
            reverse("expense-list"),
            {"title": "New expense", "amount": "10.00"},
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        expense = Expense.objects.get(id=response.data["id"])
        self.assertEqual(expense.owner, self.user_a)

    def test_owner_can_retrieve_update_and_delete_expense(self):
        self.client.force_authenticate(user=self.user_a)
        detail_url = reverse("expense-detail", args=[self.expense_a.id])

        retrieve_response = self.client.get(detail_url)
        self.assertEqual(retrieve_response.status_code, status.HTTP_200_OK)
        self.assertEqual(retrieve_response.data["title"], "User A expense")

        update_response = self.client.patch(detail_url, {"amount": "60.00"})
        self.assertEqual(update_response.status_code, status.HTTP_200_OK)
        self.expense_a.refresh_from_db()
        self.assertEqual(str(self.expense_a.amount), "60.00")

        delete_response = self.client.delete(detail_url)
        self.assertEqual(delete_response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Expense.objects.filter(id=self.expense_a.id).exists())
