from django.contrib.auth.tokens import PasswordResetTokenGenerator


class AccountActivationTokenGenerator(PasswordResetTokenGenerator):
    """
    Generate unique, single-use activation tokens.
    Hashing user.is_active ensures the token automatically becomes invalid
    and cannot be reused once the user is activated.
    """

    def _make_hash_value(self, user, timestamp):
        return (
            str(user.pk)
            + str(timestamp)
            + str(user.is_active)
            + str(user.email)
        )


account_activation_token = AccountActivationTokenGenerator()

