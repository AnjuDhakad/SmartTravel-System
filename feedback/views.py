from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import Feedback


@login_required
def feedback_home(request):
    if request.method == "POST":
        category = request.POST.get("category", "general")
        title = request.POST.get("title", "").strip()[:120]
        message = request.POST.get("message", "").strip()
        valid_categories = {key for key, _ in Feedback.CATEGORY_CHOICES}

        try:
            rating = int(request.POST.get("rating", ""))
        except ValueError:
            rating = 0

        if rating < 1 or rating > 5:
            messages.error(request, "Please select a star rating from 1 to 5.")
        elif category not in valid_categories:
            messages.error(request, "Please choose a valid category.")
        elif not message:
            messages.error(request, "Please write a short comment.")
        elif len(message) > 1000:
            messages.error(request, "Comment must be 1000 characters or fewer.")
        else:
            Feedback.objects.create(
                user=request.user,
                category=category,
                rating=rating,
                title=title,
                message=message,
            )
            messages.success(request, "Thank you! Your feedback was submitted.")
            return redirect("feedback:home")

    stats = Feedback.objects.aggregate(avg=Avg("rating"), total=Count("id"))
    breakdown = {
        row["rating"]: row["c"]
        for row in Feedback.objects.values("rating").annotate(c=Count("id"))
    }
    total = stats["total"] or 0
    rating_bars = [
        {
            "stars": s,
            "count": breakdown.get(s, 0),
            "percent": round(breakdown.get(s, 0) * 100 / total) if total else 0,
        }
        for s in range(5, 0, -1)
    ]

    context = {
        "categories": Feedback.CATEGORY_CHOICES,
        "my_feedback": Feedback.objects.filter(user=request.user),
        "recent_feedback": Feedback.objects.select_related("user")[:10],
        "average_rating": round(stats["avg"], 1) if stats["avg"] else 0,
        "total_feedback": total,
        "rating_bars": rating_bars,
        "form_data": request.POST if request.method == "POST" else {},
    }
    return render(request, "feedback/feedback.html", context)


@login_required
@require_POST
def delete_feedback(request, feedback_id):
    item = get_object_or_404(Feedback, id=feedback_id, user=request.user)
    item.delete()
    messages.success(request, "Your feedback was removed.")
    return redirect("feedback:home")
