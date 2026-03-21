from pydantic import BaseModel, RootModel


class OutputConfig(BaseModel):
    default_column_width: float


class OutputsConfig(RootModel[dict[str, OutputConfig]]):
    def __getitem__(self, output_name: str) -> OutputConfig:
        return self.root[output_name]

    def get(self, output_name: str) -> OutputConfig | None:
        return self.root.get(output_name)

    def __iter__(self) -> iter[OutputConfig]:
        return iter(self.root)

    def items(self):
        return self.root.items()
