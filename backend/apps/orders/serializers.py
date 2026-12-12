"""Serializers for Phase 3 checkout validation and idempotent submission."""

from rest_framework import serializers

from .models import CheckoutSubmission, SimulatedPaymentMethod


class CheckoutValidateSerializer(serializers.Serializer):
    """Input validation for checkout summary preview."""

    shipping_address_public_id = serializers.UUIDField()
    payment_method = serializers.ChoiceField(
        choices=SimulatedPaymentMethod.choices,
        required=False,
        default=SimulatedPaymentMethod.SIMULATED_CARD,
    )


class CheckoutExecuteSerializer(serializers.Serializer):
    """Input validation for idempotent multi-vendor checkout submission."""

    shipping_address_public_id = serializers.UUIDField()
    idempotency_key = serializers.CharField(max_length=128, required=False, allow_blank=True)
    payment_method = serializers.ChoiceField(
        choices=SimulatedPaymentMethod.choices,
        required=False,
        default=SimulatedPaymentMethod.SIMULATED_CARD,
    )
    simulate_outcome = serializers.ChoiceField(
        choices=("succeed", "pending", "fail"),
        required=False,
        default="succeed",
    )


class CheckoutSubmissionSerializer(serializers.ModelSerializer):
    """Authoritative response representation of a CheckoutSubmission."""

    order_public_id = serializers.SerializerMethodField()

    class Meta:
        model = CheckoutSubmission
        fields = (
            "public_id",
            "order_public_id",
            "order_reference",
            "status",
            "currency",
            "subtotal_amount",
            "shipping_amount",
            "tax_amount",
            "total_amount",
            "shipping_address_snapshot",
            "vendor_order_plan",
            "payment_method",
            "payment_status",
            "payment_reference",
            "failure_reason",
            "created_at",
        )
        read_only_fields = fields

    def get_order_public_id(self, obj):
        try:
            return str(obj.order.public_id)
        except CheckoutSubmission.order.RelatedObjectDoesNotExist:
            return None
