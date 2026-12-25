class ShopError(Exception):
    """A problem the visitor can fix. `message` is a gettext id, `params` fills its placeholders."""

    def __init__(self, message: str, field: str = "", **params: object) -> None:
        super().__init__(message)
        self.message = message
        self.field = field
        self.params = params
