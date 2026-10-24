from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from analysis.selectors.runs import runs_for_user
from common.pagination import DefaultPagination
from dashboard.api.serializers import (
    DashboardHistoryPageSerializer,
    DashboardHistoryQuerySerializer,
    DashboardHistoryRunSerializer,
    DashboardOverviewQuerySerializer,
    DashboardOverviewSerializer,
    ProjectDashboardQuerySerializer,
    ProjectDashboardSerializer,
)
from dashboard.selectors.overview import dashboard_overview, history_summary, project_dashboard
from findings.selectors.stats import severity_counts_by_run
from projects.selectors.projects import get_project_for_user


class DashboardOverviewView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[DashboardOverviewQuerySerializer],
        responses={200: DashboardOverviewSerializer},
    )
    def get(self, request):
        query = DashboardOverviewQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        payload = dashboard_overview(
            request.user,
            recent_limit=query.validated_data["recent"],
            trend_days=query.validated_data["trend_days"],
        )
        return Response(payload)


class ProjectDashboardView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[ProjectDashboardQuerySerializer],
        responses={200: ProjectDashboardSerializer},
    )
    def get(self, request, project_id):
        project = get_project_for_user(request.user, project_id)
        query = ProjectDashboardQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        payload = project_dashboard(
            project,
            timeline_limit=query.validated_data["timeline"],
        )
        return Response(payload)


class DashboardHistoryView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]
    pagination_class = DefaultPagination
    serializer_class = DashboardHistoryRunSerializer

    @extend_schema(
        parameters=[DashboardHistoryQuerySerializer],
        responses={200: DashboardHistoryPageSerializer},
    )
    def get(self, request):
        query = DashboardHistoryQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        project = None
        project_id = query.validated_data.get("project")
        if project_id:
            project = get_project_for_user(request.user, project_id)

        queryset = runs_for_user(
            request.user,
            project=project,
            status=query.validated_data.get("status"),
            date_from=query.validated_data.get("date_from"),
            date_to=query.validated_data.get("date_to"),
        )

        page = self.paginate_queryset(queryset)
        page_counts = severity_counts_by_run([run.id for run in page])
        serializer = self.get_serializer(
            page,
            many=True,
            context={"severity_by_run": page_counts},
        )
        paginated = self.get_paginated_response(serializer.data)
        payload = dict(paginated.data)
        payload["summary"] = history_summary(queryset)
        payload["filters"] = {
            "project": str(project.id) if project is not None else None,
            "status": query.validated_data.get("status"),
            "date_from": (
                query.validated_data["date_from"].isoformat()
                if query.validated_data.get("date_from")
                else None
            ),
            "date_to": (
                query.validated_data["date_to"].isoformat()
                if query.validated_data.get("date_to")
                else None
            ),
        }
        return Response(payload)
