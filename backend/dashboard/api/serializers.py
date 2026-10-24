from rest_framework import serializers

RUN_STATUS_CHOICES = (
    ("pending", "En attente"),
    ("running", "En cours"),
    ("completed", "Terminée"),
    ("failed", "Échouée"),
)


class SeverityCountsSerializer(serializers.Serializer):
    critical = serializers.IntegerField(default=0)
    high = serializers.IntegerField(default=0)
    medium = serializers.IntegerField(default=0)
    low = serializers.IntegerField(default=0)
    info = serializers.IntegerField(default=0)


class DashboardOverviewQuerySerializer(serializers.Serializer):
    recent = serializers.IntegerField(min_value=1, max_value=50, default=10)
    trend_days = serializers.IntegerField(min_value=7, max_value=90, default=30)


class ProjectCountsSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    ready = serializers.IntegerField()
    importing = serializers.IntegerField()
    failed = serializers.IntegerField()
    analyzed = serializers.IntegerField()
    unanalyzed = serializers.IntegerField()


class CurrentOverviewSerializer(serializers.Serializer):
    scope = serializers.CharField()
    analyzed_projects = serializers.IntegerField()
    findings_total = serializers.IntegerField()
    severity_counts = SeverityCountsSerializer()
    category_counts = serializers.DictField(child=serializers.IntegerField())
    analyzer_counts = serializers.DictField(child=serializers.IntegerField())
    files_scanned = serializers.IntegerField()
    last_completed_at = serializers.DateTimeField(allow_null=True)


class HistoryOverviewSerializer(serializers.Serializer):
    scope = serializers.CharField()
    runs_total = serializers.IntegerField()
    completed_runs = serializers.IntegerField()
    failed_runs = serializers.IntegerField()
    active_runs = serializers.IntegerField()
    findings_observed = serializers.IntegerField()
    severity_counts = SeverityCountsSerializer()
    files_scanned = serializers.IntegerField()
    first_completed_at = serializers.DateTimeField(allow_null=True)
    last_completed_at = serializers.DateTimeField(allow_null=True)


class RunSummarySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    project_id = serializers.UUIDField()
    project_name = serializers.CharField()
    status = serializers.CharField()
    findings_count = serializers.IntegerField()
    severity_counts = SeverityCountsSerializer()
    files_scanned = serializers.IntegerField()
    duration_ms = serializers.IntegerField(allow_null=True)
    truncated = serializers.BooleanField()
    error = serializers.CharField()
    created_at = serializers.DateTimeField()
    started_at = serializers.DateTimeField(allow_null=True)
    completed_at = serializers.DateTimeField(allow_null=True)


class TrendPointSerializer(serializers.Serializer):
    date = serializers.DateField()
    completed_runs = serializers.IntegerField()
    findings_observed = serializers.IntegerField()
    severity_counts = SeverityCountsSerializer()


class TrendSerializer(serializers.Serializer):
    days = serializers.IntegerField()
    scope = serializers.CharField()
    points = TrendPointSerializer(many=True)


class DashboardOverviewSerializer(serializers.Serializer):
    generated_at = serializers.DateTimeField()
    projects = ProjectCountsSerializer()
    current = CurrentOverviewSerializer()
    history = HistoryOverviewSerializer()
    recent_runs = RunSummarySerializer(many=True)
    trend = TrendSerializer()
    notes = serializers.DictField(child=serializers.CharField())


class ProjectBriefSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    description = serializers.CharField()
    source_type = serializers.CharField()
    import_status = serializers.CharField()
    files_count = serializers.IntegerField()
    skipped_files_count = serializers.IntegerField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class TopFileSerializer(serializers.Serializer):
    file_path = serializers.CharField()
    count = serializers.IntegerField()


class RunDetailSerializer(RunSummarySerializer):
    category_counts = serializers.DictField(child=serializers.IntegerField())
    analyzer_counts = serializers.DictField(child=serializers.IntegerField())
    top_files = TopFileSerializer(many=True)


class RunComparisonSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    completed_at = serializers.DateTimeField(allow_null=True)
    findings_count = serializers.IntegerField()
    severity_counts = SeverityCountsSerializer()
    files_scanned = serializers.IntegerField()
    truncated = serializers.BooleanField()


class DashboardDeltaSerializer(serializers.Serializer):
    basis = serializers.CharField()
    findings = serializers.IntegerField()
    severity = SeverityCountsSerializer()
    comparable = serializers.BooleanField()
    note = serializers.CharField()


class ProjectHistorySerializer(serializers.Serializer):
    scope = serializers.CharField()
    runs_total = serializers.IntegerField()
    completed_runs = serializers.IntegerField()
    failed_runs = serializers.IntegerField()
    active_runs = serializers.IntegerField()
    findings_observed = serializers.IntegerField()
    severity_counts = SeverityCountsSerializer()
    files_scanned = serializers.IntegerField()
    first_completed_at = serializers.DateTimeField(allow_null=True)
    last_completed_at = serializers.DateTimeField(allow_null=True)
    timeline = RunSummarySerializer(many=True)


class ProjectDashboardQuerySerializer(serializers.Serializer):
    timeline = serializers.IntegerField(min_value=1, max_value=50, default=20)


class ProjectDashboardSerializer(serializers.Serializer):
    generated_at = serializers.DateTimeField()
    project = ProjectBriefSerializer()
    active_run = RunSummarySerializer(allow_null=True)
    latest_completed_run = RunDetailSerializer(allow_null=True)
    previous_completed_run = RunComparisonSerializer(allow_null=True)
    delta = DashboardDeltaSerializer(allow_null=True)
    history = ProjectHistorySerializer()
    notes = serializers.DictField(child=serializers.CharField())


class DashboardHistoryQuerySerializer(serializers.Serializer):
    project = serializers.UUIDField(required=False)
    status = serializers.ChoiceField(choices=RUN_STATUS_CHOICES, required=False)
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)

    def validate(self, attrs):
        date_from = attrs.get("date_from")
        date_to = attrs.get("date_to")
        if date_from and date_to and date_from > date_to:
            raise serializers.ValidationError(
                {"date_to": ["La date de fin doit être postérieure à la date de début."]}
            )
        return attrs


class DashboardHistoryRunSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    project_id = serializers.UUIDField(read_only=True)
    project_name = serializers.CharField(source="project.name", read_only=True)
    status = serializers.CharField(read_only=True)
    findings_count = serializers.SerializerMethodField()
    severity_counts = serializers.SerializerMethodField()
    files_scanned = serializers.IntegerField(read_only=True)
    duration_ms = serializers.IntegerField(read_only=True, allow_null=True)
    truncated = serializers.BooleanField(read_only=True)
    error = serializers.CharField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    completed_at = serializers.DateTimeField(read_only=True, allow_null=True)

    def _counts(self, obj):
        by_run = self.context.get("severity_by_run", {})
        return by_run.get(obj.id) or {
            "critical": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
            "info": 0,
        }

    def get_findings_count(self, obj) -> int:
        return sum(self._counts(obj).values())

    def get_severity_counts(self, obj) -> dict:
        return self._counts(obj)


class DashboardHistorySummarySerializer(serializers.Serializer):
    runs_total = serializers.IntegerField()
    completed_runs = serializers.IntegerField()
    failed_runs = serializers.IntegerField()
    active_runs = serializers.IntegerField()
    findings_observed = serializers.IntegerField()
    severity_counts = SeverityCountsSerializer()
    files_scanned = serializers.IntegerField()
    first_completed_at = serializers.DateTimeField(allow_null=True)
    last_completed_at = serializers.DateTimeField(allow_null=True)


class DashboardHistoryPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.CharField(allow_null=True)
    previous = serializers.CharField(allow_null=True)
    summary = DashboardHistorySummarySerializer()
    filters = serializers.DictField()
    results = DashboardHistoryRunSerializer(many=True)
