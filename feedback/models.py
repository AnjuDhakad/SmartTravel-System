from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Feedback(models.Model):
    CATEGORY_CHOICES = [
        ("search", "Route Search"),
        ("compare", "Compare Transport"),
        ("assistant", "Travel Assistant"),
        ("hotel", "Hotel Price Prediction"),
        ("general", "Overall Experience"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="feedbacks",
    )
    category = models.CharField(
        max_length=20, choices=CATEGORY_CHOICES, default="general"
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    title = models.CharField(max_length=120, blank=True)
    message = models.TextField(max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "feedback"

    def __str__(self):
        return f"{self.user} - {self.get_category_display()} ({self.rating}/5)"
