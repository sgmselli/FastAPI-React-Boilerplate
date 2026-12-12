class AlreadySubscribed(Exception):
    def __init__(self):
        super().__init__("You already have a subscription.")

class NoActiveSubscription(Exception):
    def __init__(self):
        super().__init__("You don't have an active subscription.")
