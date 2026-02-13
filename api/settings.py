from pydantic.v1 import BaseSettings

class Settings(BaseSettings):

    DATABASE_HOST: str
    DATABASE_PORT: int
    DATABASE_USER: str
    DATABASE_PASSWORD: str
    DATABASE_NAME: str


    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"
