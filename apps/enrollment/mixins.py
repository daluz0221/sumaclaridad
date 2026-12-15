from django.shortcuts import get_object_or_404
from apps.catalog.models import Course
from apps.enrollment.access import render_access_denied
from apps.enrollment.models import Enrollment

class CourseEnrollmentRequiredMixin:
    """Exige matrícula vigente del curso de la URL. Staff pasa."""

    course_slug_url_kwarg = 'course_slug'

    def dispatch(self, request, *args, **kwargs):
        courses = Course.objects.all()
        if not (request.user.is_staff or request.user.is_superuser):
            courses = courses.filter(is_published=True)
        self.course = get_object_or_404(
            courses,
            slug=kwargs[self.course_slug_url_kwarg],
        )

        if request.user.is_staff or request.user.is_superuser:
            self.enrollment = (
                Enrollment.objects.filter(
                    user=request.user,
                    course=self.course,
                ).first()
            )

            return super().dispatch(request, *args, **kwargs)

        enrollment = Enrollment.objects.in_effect().filter(
            user=request.user,
            course=self.course,
        ).first()

        if not enrollment:
            return render_access_denied(request, course=self.course)

        self.enrollment = enrollment
        return super().dispatch(request, *args, **kwargs)