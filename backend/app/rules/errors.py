class GameError(Exception):
    """Отказ игроку. `code` переводится на фронте ключом `err_<code>`."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)
