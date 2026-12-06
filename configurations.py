from fastapi_mail import ConnectionConfig


conf = ConnectionConfig(
    MAIL_USERNAME ="chiemeriedroid@gmail.com",
    MAIL_PASSWORD = "ceii twiz gskc xwux",
    MAIL_FROM = "chiemeriedroid@gmail.com",
    MAIL_PORT = 587,
    MAIL_SERVER = "smtp.gmail.com",
    MAIL_STARTTLS = False,
    MAIL_SSL_TLS = True,
    USE_CREDENTIALS = True,
    VALIDATE_CERTS = True
)

