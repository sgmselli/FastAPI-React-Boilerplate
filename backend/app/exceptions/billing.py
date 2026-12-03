class AlreadySubscribed(Exception):
    def __init__(self):
        super().__init__("You already have a subscription.")

class NoBillingAccount(Exception):
    def __init__(self):
        super().__init__("You do not have a billing account yet.")
