class PaymentClientException(Exception):
    def __init__(self, message: str = "An error occurred with the payment provider."):
        super().__init__(message)

class InvalidWebhook(Exception):
    def __init__(self):
        super().__init__("Webhook payload or signature is invalid.")
