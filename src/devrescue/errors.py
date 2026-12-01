"""Başlangıç iskeletinin tamamlanmamış adımları gizlememesini sağlar."""


class ModuleNotReady(NotImplementedError):
    def __init__(self, component: str, owner: str):
        self.component = component
        self.owner = owner
        super().__init__(f"{component} henüz uygulanmadı. Sorumlu: {owner}. PRD 1.3'e bakın.")
