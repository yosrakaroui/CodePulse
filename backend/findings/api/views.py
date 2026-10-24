from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from analysis.selectors.runs import get_run_for_project
from findings.api.serializers import (
    FindingFavoriteSerializer,
    FindingFilterSerializer,
    FindingSerializer,
)
from findings.selectors.findings import findings_for_project, get_finding_for_user
from findings.services.favorites import add_favorite, remove_favorite
from projects.selectors.projects import get_project_for_user


@extend_schema_view(
    get=extend_schema(parameters=[FindingFilterSerializer]),
)
class ProjectFindingListView(generics.ListAPIView):
    serializer_class = FindingSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        filters = FindingFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        project = get_project_for_user(self.request.user, self.kwargs["project_id"])

        analysis_run = None
        run_id = filters.validated_data.get("run")
        if run_id:
            analysis_run = get_run_for_project(project, run_id)

        return findings_for_project(
            project,
            user=self.request.user,
            analysis_run=analysis_run,
            include_history=filters.validated_data.get("include_history", False),
            severity=filters.validated_data.get("severity"),
            category=filters.validated_data.get("category"),
            analyzer=filters.validated_data.get("analyzer"),
            query=filters.validated_data.get("q"),
            favorite_only=filters.validated_data.get("favorites", False),
        )


class FindingDetailView(generics.RetrieveAPIView):
    serializer_class = FindingSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return get_finding_for_user(self.request.user, self.kwargs["pk"])


class FindingFavoriteView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses={200: FindingFavoriteSerializer})
    def post(self, request, pk):
        finding = get_finding_for_user(request.user, pk)
        add_favorite(request.user, finding)
        return Response({"finding_id": finding.id, "is_favorite": True})

    @extend_schema(request=None, responses={200: FindingFavoriteSerializer})
    def delete(self, request, pk):
        finding = get_finding_for_user(request.user, pk)
        remove_favorite(request.user, finding)
        return Response({"finding_id": finding.id, "is_favorite": False})
