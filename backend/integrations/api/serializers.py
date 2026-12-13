from rest_framework import serializers


class GitHubActionsStatusSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()
    configured = serializers.BooleanField()
    reason = serializers.CharField(allow_blank=True)
    message = serializers.CharField(allow_blank=True)
    token_configured = serializers.BooleanField()
    read_only = serializers.BooleanField()


class GitHubWorkflowRunSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    status = serializers.CharField()
    conclusion = serializers.CharField(allow_blank=True)
    branch = serializers.CharField(allow_blank=True)
    commit_sha = serializers.CharField(allow_blank=True)
    run_number = serializers.IntegerField()
    created_at = serializers.CharField(allow_null=True)
    updated_at = serializers.CharField(allow_null=True)
    link = serializers.CharField(allow_blank=True)


class GitHubWorkflowListSerializer(serializers.Serializer):
    read_only = serializers.BooleanField()
    repository = serializers.CharField()
    results = GitHubWorkflowRunSerializer(many=True)


class GitHubWorkflowJobSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    status = serializers.CharField()
    conclusion = serializers.CharField(allow_blank=True)
    started_at = serializers.CharField(allow_null=True)
    completed_at = serializers.CharField(allow_null=True)
    link = serializers.CharField(allow_blank=True)


class GitHubWorkflowDetailSerializer(serializers.Serializer):
    read_only = serializers.BooleanField()
    workflow = serializers.DictField()
    jobs = GitHubWorkflowJobSerializer(many=True)


class GitHubDeploymentSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    environment = serializers.CharField(allow_blank=True)
    status = serializers.CharField()
    ref = serializers.CharField(allow_blank=True)
    commit_sha = serializers.CharField(allow_blank=True)
    created_at = serializers.CharField(allow_null=True)
    updated_at = serializers.CharField(allow_null=True)
    description = serializers.CharField(allow_blank=True)
    link = serializers.CharField()


class GitHubDeploymentListSerializer(serializers.Serializer):
    read_only = serializers.BooleanField()
    repository = serializers.CharField()
    results = GitHubDeploymentSerializer(many=True)


class GitLabStatusSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()
    configured = serializers.BooleanField()
    reason = serializers.CharField(allow_blank=True)
    message = serializers.CharField(allow_blank=True)
    base_url = serializers.CharField(allow_blank=True)
    token_configured = serializers.BooleanField()


class PipelineSummarySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    iid = serializers.IntegerField(allow_null=True)
    status = serializers.CharField()
    branch = serializers.CharField(allow_blank=True)
    commit_sha = serializers.CharField(allow_blank=True)
    commit_short_id = serializers.CharField(allow_blank=True)
    duration_seconds = serializers.IntegerField(allow_null=True)
    source = serializers.CharField(allow_blank=True)
    created_at = serializers.CharField(allow_null=True)
    updated_at = serializers.CharField(allow_null=True)
    finished_at = serializers.CharField(allow_null=True)
    link = serializers.CharField()


class PipelineListResponseSerializer(serializers.Serializer):
    configured = serializers.BooleanField()
    read_only = serializers.BooleanField()
    reason = serializers.CharField(allow_blank=True)
    message = serializers.CharField(allow_blank=True)
    project_path = serializers.CharField()
    base_url = serializers.CharField()
    truncated = serializers.BooleanField()
    results = PipelineSummarySerializer(many=True)


class PipelineJobSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    stage = serializers.CharField()
    status = serializers.CharField()
    duration_seconds = serializers.IntegerField(allow_null=True)
    allow_failure = serializers.BooleanField()
    created_at = serializers.CharField(allow_null=True)
    started_at = serializers.CharField(allow_null=True)
    finished_at = serializers.CharField(allow_null=True)
    link = serializers.CharField()


class PipelineDetailResponseSerializer(serializers.Serializer):
    configured = serializers.BooleanField()
    read_only = serializers.BooleanField()
    reason = serializers.CharField(allow_blank=True)
    message = serializers.CharField(allow_blank=True)
    project_path = serializers.CharField()
    base_url = serializers.CharField()
    truncated = serializers.BooleanField()
    pipeline = PipelineSummarySerializer()
    stages = serializers.ListField(child=serializers.CharField())
    jobs = PipelineJobSerializer(many=True)


class DeploymentJobSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    link = serializers.CharField()


class DeploymentSummarySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    iid = serializers.IntegerField(allow_null=True)
    status = serializers.CharField()
    ref = serializers.CharField(allow_blank=True)
    commit_sha = serializers.CharField(allow_blank=True)
    environment = serializers.CharField(allow_blank=True)
    created_at = serializers.CharField(allow_null=True)
    updated_at = serializers.CharField(allow_null=True)
    finished_at = serializers.CharField(allow_null=True)
    job = DeploymentJobSerializer(allow_null=True)
    link = serializers.CharField()


class EnvironmentSummarySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField(allow_blank=True)
    state = serializers.CharField()
    link = serializers.CharField()
    last_deployment = DeploymentSummarySerializer(allow_null=True)


class EnvironmentListResponseSerializer(serializers.Serializer):
    configured = serializers.BooleanField()
    read_only = serializers.BooleanField()
    reason = serializers.CharField(allow_blank=True)
    message = serializers.CharField(allow_blank=True)
    project_path = serializers.CharField()
    base_url = serializers.CharField()
    truncated = serializers.BooleanField()
    results = EnvironmentSummarySerializer(many=True)


class DeploymentListResponseSerializer(serializers.Serializer):
    configured = serializers.BooleanField()
    read_only = serializers.BooleanField()
    reason = serializers.CharField(allow_blank=True)
    message = serializers.CharField(allow_blank=True)
    project_path = serializers.CharField()
    base_url = serializers.CharField()
    truncated = serializers.BooleanField()
    results = DeploymentSummarySerializer(many=True)
