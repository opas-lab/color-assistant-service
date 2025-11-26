import os
import yaml
from pydantic import BaseModel, create_model


class Config(BaseModel):
    @classmethod
    def from_file(cls, config_file: str):
        with open(config_file, "r", encoding="utf-8") as file:
            cfg = yaml.safe_load(file)

        def update_config(d, env_prefix=""):
            if d is None:
                return

            for k, v in d.items():
                env_key = (env_prefix + k).upper()
                if env_key in os.environ:
                    d[k] = os.environ[env_key]
                if isinstance(v, dict):
                    update_config(d[k], env_prefix + k + "_")

        update_config(cfg)

        def dict_to_model(d, name="DynamicModel"):
            if d is None:
                return None

            fields = {
                k: (
                    (dict_to_model(v, name + k.capitalize()), ...)
                    if isinstance(v, dict)
                    else (type(v), ...)
                )
                for k, v in d.items()
            }
            return create_model(name, **fields)

        dynamic_model = dict_to_model(cfg)
        if dynamic_model is None:
            return None

        return dynamic_model(**cfg)


# Read config from config.yaml
base_dir = os.path.dirname(os.path.abspath(__file__))
file_name = "config.yaml" if os.path.exists(os.path.join(base_dir, "config.yaml")) else "config_template.yaml"
config_file_path = os.path.join(base_dir, file_name)
CFG = Config.from_file(config_file_path)


if __name__ == "__main__":
    import tempfile

    # Test the Config class
    config_content = """
        llm:
            model_name: gpt-4o
            temperature: 0.0
    """

    with tempfile.NamedTemporaryFile(mode="w+", delete=False) as config_file:
        config_file.write(config_content)
        config_file.flush()
        config_file_path = config_file.name

    config = Config.from_file(config_file_path)
    assert config.llm.model_name == "gpt-4o", "Model name is not 'gpt-4o'"
    assert config.llm.temperature == 0.0, "Temperature is not 0.0"

    os.environ["LLM_MODEL_NAME"] = "chatgpt"
    config = Config.from_file(config_file_path)
    assert config.llm.model_name == "chatgpt", "Model name is not 'chatgpt'"

    os.remove(config_file_path)
