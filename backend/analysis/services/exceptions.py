class AnalysisError(Exception):
    """Erreur métier contrôlée du module analysis."""


class AnalysisRejected(AnalysisError):
    """L'analyse ne peut pas démarrer pour une raison explicable à l'utilisateur."""

    def __init__(self, message: str, *, code: str = "analysis_rejected"):
        super().__init__(message)
        self.code = code


class AnalysisInProgress(AnalysisError):
    def __init__(self, run_id):
        super().__init__("Une analyse est déjà en cours pour ce projet.")
        self.run_id = run_id
