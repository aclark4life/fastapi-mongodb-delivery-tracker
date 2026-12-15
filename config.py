import os

from dotenv import load_dotenv

# Load environment variables from .env
load_dotenv()

class Settings:
    MONGODB_URI = os.getenv("MONGODB_URI")

    MONGODB_DATABASE = os.getenv(
        "MONGODB_DATABASE",
        "fleet_tracking"
    )

    def validate(self):
        if not self.MONGODB_URI:
            raise ValueError(
                "MONGODB_URI is missing from .env"
            )

settings = Settings()
settings.validate()