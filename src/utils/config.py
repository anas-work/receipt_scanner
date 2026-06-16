from pathlib import Path
import yaml


class Config:
    def __init__(self, config_path="configs/config.yaml"):
        with open(config_path, "r") as file:
            self.config = yaml.safe_load(file)

    def get(self, key, default=None):
        keys = key.split(".")
        value = self.config

        for k in keys:
            if not isinstance(value, dict):
                return default

            value = value.get(k)

            if value is None:
                return default

        return value


config = Config()