from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.formations.api.exceptions import (
    FormationCannotStart,
    ProjectReadinessConflict,
    ProjectRunConflict,
    SprintConflict,
)
from apps.formations.api.permissions import IsActiveAdminUser
from apps.formations.api.serializers import (
    CompleteSprintInputSerializer,
    EmptyActionInputSerializer,
    MyReadyCheckSerializer,
    OpenSprintInputSerializer,
    ProjectReadinessCandidateQuerySerializer,
    ProjectReadinessSerializer,
    ProjectRunDashboardSerializer,
    ProjectRunLifecycleSerializer,
    ProjectRunDesignWorkspaceInputSerializer,
    ProjectRunDesignWorkspaceSerializer,
    ProjectRunRepositoryInputSerializer,
    ProjectRunWorkspaceSerializer,
    ReadyCheckConfirmInputSerializer,
    ReadyCheckSerializer,
    RequestSprintChangesInputSerializer,
    ReplacementInputSerializer,
    SprintRunDetailSerializer,
    SprintRunSerializer,
    SprintSubmissionInputSerializer,
    StaffProjectRunRepositorySerializer,
    StaffSprintRunDetailSerializer,
    StaffSprintRunListSerializer,
    TeamFormationInputSerializer,
    TeamFormationSerializer,
)
from apps.formations.exceptions import (
    ActiveProjectReadinessExists,
    DesignWorkspaceAccessDenied,
    DesignWorkspaceRequired,
    FormationAlreadyReady,
    FormationCompletionConflict,
    InvalidFormationMembers,
    InvalidFormationReadiness,
    InvalidFormationStack,
    InvalidGithubUsername,
    InvalidDesignWorkspaceUrl,
    InvalidDeploymentUrl,
    InvalidFinalCommitUrl,
    InvalidReviewFeedback,
    InvalidProjectReadinessSelection,
    InvalidRepositoryUrl,
    MemberHasActiveProjectRun,
    MemberHasUnresolvedFormation,
    ProjectRunDeadlineNotReached,
    ProjectRunRepositoryRequired,
    ProjectRunTransitionNotAllowed,
    GithubUsernameRequired,
    ReadyCheckExpired,
    ReadyCheckNotPending,
    ReadyCheckNotReplaceable,
    RepositoryAlreadyAssigned,
    SprintAccessDenied,
    SprintDeadlinePassed,
    SprintRuntimeConfigurationError,
    SprintTransitionNotAllowed,
)
from apps.formations.models import (
    ProjectReadiness,
    ProjectRun,
    ReadyCheck,
    SprintRun,
    TeamFormation,
)
from apps.formations.selectors import (
    active_project_readiness_candidates,
    active_project_readiness_for_user,
    active_project_run_for_user,
    active_project_runs_for_staff,
    active_sprint_run_for_user,
    current_ready_checks_for_user,
    formation_detail,
    formation_list,
    project_run_sprints_for_staff,
    ready_check_detail,
    sprint_run_detail_for_staff,
)
from apps.formations.services import (
    confirm_ready_check,
    complete_sprint,
    create_project_readiness,
    create_team_formation,
    decline_ready_check,
    mark_project_run_incomplete,
    mark_sprint_under_review,
    open_sprint,
    replace_ready_check_member,
    request_sprint_changes,
    submit_sprint,
    update_project_run_design_workspace,
    update_project_run_repository,
)
from apps.projects.api.exceptions import ProjectConfigurationUnavailable
from apps.projects.exceptions import ProjectConfigurationError
from apps.projects.models import ProjectVersion


@method_decorator(csrf_protect, name="dispatch")
class MyProjectReadinessView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            readiness = active_project_readiness_for_user(user=request.user)
        except ProjectReadiness.DoesNotExist as exc:
            raise NotFound("Active project readiness not found.") from exc
        return Response(ProjectReadinessSerializer(readiness).data)

    def post(self, request):
        serializer = EmptyActionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            # Keep this request's transaction open until the response body is
            # built. Arrival is registered with on_commit inside readiness
            # creation, so it runs only after that commit and cannot roll the
            # saved readiness back or change this response.
            with transaction.atomic():
                readiness = create_project_readiness(
                    user=request.user,
                    session=request.session,
                )
                payload = ProjectReadinessSerializer(
                    active_project_readiness_for_user(user=readiness.user)
                ).data
        except InvalidProjectReadinessSelection as exc:
            raise ValidationError(
                {
                    "readiness": [
                        "A valid exact-version stack confirmation is required."
                    ]
                }
            ) from exc
        except ActiveProjectReadinessExists as exc:
            raise ProjectReadinessConflict(
                "The user already has an active project readiness."
            ) from exc
        except MemberHasUnresolvedFormation as exc:
            raise ProjectReadinessConflict(
                "The user is already in a current proposed formation."
            ) from exc
        except MemberHasActiveProjectRun as exc:
            raise ProjectReadinessConflict(
                "The user already has an active ProjectRun."
            ) from exc
        except ProjectConfigurationError as exc:
            raise ProjectConfigurationUnavailable from exc
        return Response(payload, status=status.HTTP_201_CREATED)


def _formation_error(exc, *, readiness_field="readiness_ids"):
    if isinstance(exc, InvalidFormationReadiness):
        return ValidationError(
            {
                readiness_field: [
                    "Active readiness for the required exact ProjectVersion is required."
                ]
            }
        )
    if isinstance(exc, InvalidFormationMembers):
        return ValidationError(
            {
                readiness_field: [
                    "Readinesses must represent unique active users with the required roles."
                ]
            }
        )
    if isinstance(exc, InvalidFormationStack):
        return ValidationError(
            {
                readiness_field: [
                    "A readiness stack is not valid for its exact project role."
                ]
            }
        )
    if isinstance(exc, MemberHasUnresolvedFormation):
        return FormationCannotStart(
            "A selected user is already in a current proposed formation."
        )
    if isinstance(exc, MemberHasActiveProjectRun):
        return FormationCannotStart(
            "A selected user already has an active ProjectRun."
        )
    if isinstance(exc, ProjectConfigurationError):
        return ProjectConfigurationUnavailable()
    return None


class ProjectReadinessCandidateListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        serializer = ProjectReadinessCandidateQuerySerializer(
            data=request.query_params
        )
        serializer.is_valid(raise_exception=True)
        project_version_id = serializer.validated_data["project_version_id"]
        if not ProjectVersion.objects.filter(
            id=project_version_id,
            published_at__isnull=False,
        ).exists():
            raise NotFound("Published project version not found.")
        return Response(
            ProjectReadinessSerializer(
                active_project_readiness_candidates(
                    project_version_id=project_version_id
                ),
                many=True,
            ).data
        )


class TeamFormationListCreateView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response(TeamFormationSerializer(formation_list(), many=True).data)

    def post(self, request):
        serializer = TeamFormationInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            formation = create_team_formation(
                created_by=request.user,
                readiness_ids=serializer.validated_data["readiness_ids"],
            )
        except (
            InvalidFormationMembers,
            InvalidFormationReadiness,
            InvalidFormationStack,
            MemberHasActiveProjectRun,
            MemberHasUnresolvedFormation,
            ProjectConfigurationError,
        ) as exc:
            raise _formation_error(exc) from exc
        return Response(
            TeamFormationSerializer(formation_detail(formation_id=formation.id)).data,
            status=status.HTTP_201_CREATED,
        )


class TeamFormationDetailView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request, formation_id):
        try:
            formation = formation_detail(formation_id=formation_id)
        except ObjectDoesNotExist as exc:
            raise NotFound("Team formation not found.") from exc
        return Response(TeamFormationSerializer(formation).data)


class ReplaceReadyCheckView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, formation_id, ready_check_id):
        serializer = ReplacementInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            replacement = replace_ready_check_member(
                formation_id=formation_id,
                ready_check_id=ready_check_id,
                replacement_readiness_id=serializer.validated_data["readiness_id"],
                proposed_by=request.user,
            )
        except (ReadyCheck.DoesNotExist, TeamFormation.DoesNotExist) as exc:
            raise NotFound("Ready check not found.") from exc
        except (
            InvalidFormationMembers,
            InvalidFormationReadiness,
            InvalidFormationStack,
            MemberHasActiveProjectRun,
            MemberHasUnresolvedFormation,
            ProjectConfigurationError,
        ) as exc:
            raise _formation_error(exc, readiness_field="readiness_id") from exc
        except ReadyCheckNotReplaceable as exc:
            raise ValidationError(
                {"ready_check": ["Only a declined or expired slot can be replaced."]}
            ) from exc
        except FormationAlreadyReady as exc:
            raise ValidationError(
                {"formation": ["A fully confirmed formation cannot be replaced."]}
            ) from exc
        return Response(
            ReadyCheckSerializer(ready_check_detail(ready_check_id=replacement.id)).data,
            status=status.HTTP_201_CREATED,
        )


class MyReadyCheckListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(
            MyReadyCheckSerializer(
                current_ready_checks_for_user(user=request.user), many=True
            ).data
        )


class ReadyCheckResponseView(APIView):
    permission_classes = [IsAuthenticated]
    action = None
    input_serializer_class = EmptyActionInputSerializer

    def post(self, request, ready_check_id):
        input_serializer = self.input_serializer_class(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        service = confirm_ready_check if self.action == "confirm" else decline_ready_check
        service_kwargs = {
            "ready_check_id": ready_check_id,
            "user": request.user,
        }
        if self.action == "confirm":
            service_kwargs["github_username"] = input_serializer.validated_data.get(
                "github_username"
            )
        try:
            ready_check = service(**service_kwargs)
        except ReadyCheck.DoesNotExist as exc:
            raise NotFound("Ready check not found.") from exc
        except ReadyCheckExpired as exc:
            raise ValidationError(
                {"ready_check": ["This Ready Check has expired."]}
            ) from exc
        except ReadyCheckNotPending as exc:
            raise ValidationError(
                {"ready_check": ["This Ready Check is no longer pending."]}
            ) from exc
        except GithubUsernameRequired as exc:
            raise ValidationError(
                {
                    "github_username": [
                        "A valid GitHub username is required for this project role."
                    ]
                }
            ) from exc
        except InvalidGithubUsername as exc:
            raise ValidationError(
                {"github_username": ["Enter a valid GitHub username."]}
            ) from exc
        except MemberHasActiveProjectRun as exc:
            raise ValidationError(
                {
                    "ready_check": [
                        "A proposed member already has an active project run."
                    ]
                }
            ) from exc
        except (
            FormationCompletionConflict,
            InvalidFormationMembers,
            SprintRuntimeConfigurationError,
        ) as exc:
            raise FormationCannotStart() from exc
        return Response(
            MyReadyCheckSerializer(
                ready_check_detail(ready_check_id=ready_check.id)
            ).data
        )


class ConfirmReadyCheckView(ReadyCheckResponseView):
    action = "confirm"
    input_serializer_class = ReadyCheckConfirmInputSerializer


class DeclineReadyCheckView(ReadyCheckResponseView):
    action = "decline"


class CurrentProjectRunMixin:
    def get_project_run(self, request):
        try:
            return active_project_run_for_user(user=request.user)
        except ProjectRun.DoesNotExist as exc:
            raise NotFound("Active project run not found.") from exc


class CurrentProjectRunDashboardView(CurrentProjectRunMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(ProjectRunDashboardSerializer(self.get_project_run(request)).data)


class CurrentProjectRunWorkspaceView(CurrentProjectRunMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(ProjectRunWorkspaceSerializer(self.get_project_run(request)).data)


class StaffProjectRunRepositoryListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response(
            StaffProjectRunRepositorySerializer(
                active_project_runs_for_staff(), many=True
            ).data
        )


class StaffProjectRunRepositoryDetailView(APIView):
    permission_classes = [IsAdminUser]

    def patch(self, request, project_run_id):
        serializer = ProjectRunRepositoryInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            project_run = update_project_run_repository(
                project_run_id=project_run_id,
                actor=request.user,
                repository_url=serializer.validated_data["repository_url"],
            )
        except ProjectRun.DoesNotExist as exc:
            raise NotFound("Active ProjectRun not found.") from exc
        except InvalidRepositoryUrl as exc:
            raise ValidationError(
                {
                    "repository_url": [
                        "Enter a canonical GitHub repository root URL."
                    ]
                }
            ) from exc
        except RepositoryAlreadyAssigned as exc:
            raise ValidationError(
                {
                    "repository_url": [
                        "This repository is already assigned to another ProjectRun."
                    ]
                }
            ) from exc
        return Response(
            StaffProjectRunRepositorySerializer(
                active_project_runs_for_staff().get(id=project_run.id)
            ).data
        )


class StaffSprintRunListView(APIView):
    permission_classes = [IsActiveAdminUser]

    def get(self, request, project_run_id):
        try:
            sprint_runs = project_run_sprints_for_staff(
                project_run_id=project_run_id,
            )
        except ProjectRun.DoesNotExist as exc:
            raise NotFound("Project run not found.") from exc
        return Response(StaffSprintRunListSerializer(sprint_runs, many=True).data)


class StaffSprintRunDetailView(APIView):
    permission_classes = [IsActiveAdminUser]

    def get(self, request, project_run_id, sprint_run_id):
        try:
            sprint_run = sprint_run_detail_for_staff(
                project_run_id=project_run_id,
                sprint_run_id=sprint_run_id,
            )
        except SprintRun.DoesNotExist as exc:
            raise NotFound("Sprint not found.") from exc
        return Response(StaffSprintRunDetailSerializer(sprint_run).data)


class ProjectRunDesignWorkspaceDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, project_run_id):
        serializer = ProjectRunDesignWorkspaceInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            project_run = update_project_run_design_workspace(
                project_run_id=project_run_id,
                actor=request.user,
                design_workspace_url=serializer.validated_data[
                    "design_workspace_url"
                ],
            )
        except ProjectRun.DoesNotExist as exc:
            raise NotFound("Active ProjectRun not found.") from exc
        except DesignWorkspaceAccessDenied as exc:
            raise PermissionDenied(
                "Only the current Product Designer or Staff may update this field."
            ) from exc
        except InvalidDesignWorkspaceUrl as exc:
            raise ValidationError(
                {"design_workspace_url": ["Enter a valid design workspace URL."]}
            ) from exc
        return Response(ProjectRunDesignWorkspaceSerializer(project_run).data)


class CurrentProjectRunSprintListView(CurrentProjectRunMixin, APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        project_run = self.get_project_run(request)
        return Response(SprintRunSerializer(project_run.sprint_runs.all(), many=True).data)


class CurrentProjectRunSprintDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, sprint_run_id):
        try:
            sprint_run = active_sprint_run_for_user(
                user=request.user,
                sprint_run_id=sprint_run_id,
            )
        except (ProjectRun.DoesNotExist, SprintRun.DoesNotExist) as exc:
            raise NotFound("Sprint not found.") from exc
        return Response(SprintRunDetailSerializer(sprint_run).data)


def _empty_action_data(request):
    serializer = EmptyActionInputSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)


def _sprint_transition_error(exc):
    if isinstance(
        exc,
        (
            ProjectRunTransitionNotAllowed,
            SprintTransitionNotAllowed,
            SprintRuntimeConfigurationError,
        ),
    ):
        return SprintConflict()
    if isinstance(exc, SprintDeadlinePassed):
        return SprintConflict("The ProjectRun deadline has passed.")
    if isinstance(exc, SprintAccessDenied):
        return NotFound("Sprint not found.")
    return None


class OpenSprintView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, project_run_id, sprint_run_id):
        serializer = OpenSprintInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            sprint_run = open_sprint(
                project_run_id=project_run_id,
                sprint_run_id=sprint_run_id,
                actor=request.user,
            )
        except (ProjectRun.DoesNotExist, SprintRun.DoesNotExist) as exc:
            raise NotFound("Sprint not found.") from exc
        except (
            SprintAccessDenied,
            SprintTransitionNotAllowed,
            SprintRuntimeConfigurationError,
        ) as exc:
            raise _sprint_transition_error(exc) from exc
        return Response(SprintRunSerializer(sprint_run).data)


class SubmitSprintView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, project_run_id, sprint_run_id):
        serializer = SprintSubmissionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            sprint_run, _ = submit_sprint(
                project_run_id=project_run_id,
                sprint_run_id=sprint_run_id,
                user=request.user,
                evidence=serializer.validated_data["evidence"],
                final_commit_url=serializer.validated_data["final_commit_url"],
                deployment_url=serializer.validated_data["deployment_url"],
            )
        except (ProjectRun.DoesNotExist, SprintRun.DoesNotExist) as exc:
            raise NotFound("Sprint not found.") from exc
        except (
            SprintAccessDenied,
            SprintDeadlinePassed,
            SprintTransitionNotAllowed,
        ) as exc:
            raise _sprint_transition_error(exc) from exc
        except ProjectRunRepositoryRequired as exc:
            raise SprintConflict(
                "The canonical ProjectRun repository has not been configured."
            ) from exc
        except DesignWorkspaceRequired as exc:
            raise SprintConflict(
                "The current design workspace has not been configured."
            ) from exc
        except InvalidFinalCommitUrl as exc:
            raise ValidationError(
                {
                    "final_commit_url": [
                        "Enter an exact commit URL from this ProjectRun repository."
                    ]
                }
            ) from exc
        except InvalidDeploymentUrl as exc:
            raise ValidationError(
                {"deployment_url": ["Enter a valid deployment URL."]}
            ) from exc
        return Response(SprintRunSerializer(sprint_run).data)


class StaffSprintTransitionView(APIView):
    permission_classes = [IsAdminUser]
    service = None
    input_serializer_class = EmptyActionInputSerializer

    def post(self, request, project_run_id, sprint_run_id):
        serializer = self.input_serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            sprint_run = self.service(
                project_run_id=project_run_id,
                sprint_run_id=sprint_run_id,
                actor=request.user,
                **serializer.validated_data,
            )
        except (ProjectRun.DoesNotExist, SprintRun.DoesNotExist) as exc:
            raise NotFound("Sprint not found.") from exc
        except (
            ProjectRunTransitionNotAllowed,
            SprintAccessDenied,
            SprintRuntimeConfigurationError,
            SprintTransitionNotAllowed,
        ) as exc:
            raise _sprint_transition_error(exc) from exc
        except InvalidReviewFeedback as exc:
            raise ValidationError(
                {"feedback": ["Enter meaningful review feedback."]}
            ) from exc
        return Response(SprintRunSerializer(sprint_run).data)


class MarkProjectRunIncompleteView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, project_run_id):
        _empty_action_data(request)
        try:
            project_run = mark_project_run_incomplete(
                project_run_id=project_run_id,
                actor=request.user,
            )
        except ProjectRun.DoesNotExist as exc:
            raise NotFound("Project run not found.") from exc
        except ProjectRunDeadlineNotReached as exc:
            raise ProjectRunConflict(
                "An active ProjectRun can be marked incomplete only at or after its deadline."
            ) from exc
        except ProjectRunTransitionNotAllowed as exc:
            raise ProjectRunConflict() from exc
        return Response(ProjectRunLifecycleSerializer(project_run).data)


class MarkSprintUnderReviewView(StaffSprintTransitionView):
    service = staticmethod(mark_sprint_under_review)


class RequestSprintChangesView(StaffSprintTransitionView):
    service = staticmethod(request_sprint_changes)
    input_serializer_class = RequestSprintChangesInputSerializer


class CompleteSprintView(StaffSprintTransitionView):
    service = staticmethod(complete_sprint)
    input_serializer_class = CompleteSprintInputSerializer
