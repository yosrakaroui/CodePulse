class ProjectImportError(Exception):
    """Erreur d'import dont le message est sûr à exposer à l'utilisateur."""


class ImportRejected(ProjectImportError):
    pass


class GitImportError(ProjectImportError):
    pass


class UnsafePath(ImportRejected):
    pass
