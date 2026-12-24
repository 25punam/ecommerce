from django.db.models import Sum
from .models import CartModel


def cart_count(request):
    """Expose total cart item count to all templates."""
    if request.user.is_authenticated:
        total = (
            CartModel.objects.filter(user=request.user).aggregate(total=Sum("quantity"))["total"]
            or 0
        )
        return {"cart_count": total}
    return {"cart_count": 0}
