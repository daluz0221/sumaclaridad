from django.http import Http404
from django.views.generic import DetailView, ListView, TemplateView

from apps.catalog.i18n import get_content_language
from apps.catalog.models import Course, Module, Resource

from apps.enrollment.mixins import CourseEnrollmentRequiredMixin
from apps.enrollment.models import Certificate, Enrollment, ModuleCompletion

from apps.documents.services import fecha_hora_larga, is_s3_pdf_key
from apps.media_video.services import build_embed_url, se_esta_preparando

def _lang(user):
    return get_content_language(user)

def _published(qs, user):
    if user.is_staff or user.is_superuser:
        return qs
    
    return qs.filter(is_published=True)

def _num(module):
    """Número de módulo con dos cifras: order 3 → '03'."""
    return f'{module.order:02d}'

def _approved_module_ids(enrollment):
    """Módulos aprobados. 'pendiente' y 'rechazado' cuentan como pendientes."""
    if not enrollment:
        return set()
    return set(
        enrollment.module_completions.filter(
            estado=ModuleCompletion.Estado.APROBADO,
        ).values_list('module_id', flat=True)
    )

def _module_entries(course, user, lang, enrollment):
    """Módulos visibles para el usuario, en orden, con su estado para la maqueta."""
    approved = _approved_module_ids(enrollment)
    modules = _published(course.modules.all(), user)
    return [
        {
            'module': module,
            'titulo': module.localized_titulo(lang),
            'num': _num(module),
            'completado': module.pk in approved,
            'no_publicado': not module.is_published,
        }
        for module in modules
    ]

def _image_url(course):
    return course.image.url if course.image else None

class CursoHomeView(TemplateView):
    template_name = 'curso/home.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        lang = _lang(user)

        if user.is_staff or user.is_superuser:
            courses = Course.objects.all()
            courses = _published(courses, user)
        else:
            course_ids = Enrollment.objects.in_effect().filter(
                user=user,
            ).values_list('course_id', flat=True)
            courses = Course.objects.filter(pk__in=course_ids)
            courses = _published(courses, user)
        enrollments = {
            e.course_id: e
            for e in Enrollment.objects.in_effect().filter(user=user)
        }
        labeled = []
        for course in courses:
            labeled.append({
                'course': course,
                'titulo': course.localized_titulo(lang),
                'descripcion': course.localized_descripcion(lang),
                'image_url': _image_url(course),
                'module_count': _published(course.modules.all(), user).count(),
                'enrollment': enrollments.get(course.pk),
            })

        context['courses'] = labeled
        context['lang'] = lang
        return context

class CourseModuleListView(CourseEnrollmentRequiredMixin, ListView):
    template_name = 'curso/modules_list.html'
    context_object_name = 'modules'

    def get_queryset(self):
        qs = self.course.modules.all()
        return _published(qs, self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        lang = _lang(self.request.user)
        context['lang'] = lang
        context['course'] = self.course
        context['enrollment'] = self.enrollment
        context['course_titulo'] = self.course.localized_titulo(lang)
        context['course_descripcion'] = self.course.localized_descripcion(lang)
        module_items = _module_entries(self.course, self.request.user, lang, self.enrollment)
        completed_count = sum(1 for item in module_items if item['completado'])
        context['module_items'] = module_items
        context['completed_count'] = completed_count
        context['module_count'] = len(module_items)
        context['missing_count'] = len(module_items) - completed_count
        context['course_image_url'] = _image_url(self.course)
        # La maqueta pone la última palabra del título en peso 600 («Suma <600>Claridad</600>»).
        inicio, _, final = context['course_titulo'].rpartition(' ')
        context['course_titulo_inicio'] = inicio
        context['course_titulo_final'] = final
        context['certificate_ready'] = bool(
            self.enrollment
            and self.enrollment.is_in_effect()
            and self.enrollment.all_modules_approved()
        )
        # SPEC 09: límite de una descarga cada 24 horas. Si aún no hay certificado,
        # la primera descarga lo emite.
        certificate = (
            Certificate.objects.filter(enrollment=self.enrollment).first()
            if self.enrollment else None
        )
        proxima = certificate.proxima_descarga() if certificate else None
        context['certificate'] = certificate
        context['puede_descargar'] = certificate is None or certificate.puede_descargar()
        context['proxima_descarga_texto'] = fecha_hora_larga(proxima) if proxima else ''
        return context

class ModuleDetailView(CourseEnrollmentRequiredMixin, DetailView):
    template_name = 'curso/module_detail.html'
    context_object_name = 'module'

    def get_queryset(self):
        qs = Module.objects.filter(course=self.course)
        return _published(qs, self.request.user)

    def get_object(self, queryset=None):
        queryset = queryset or self.get_queryset()
        try:
            return queryset.get(slug=self.kwargs['module_slug'])
        except Module.DoesNotExist:
            raise Http404

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        lang = _lang(self.request.user)
        resources = self.object.resources.all()
        resources = _published(resources, self.request.user)
        context['lang'] = lang
        context['course'] = self.course
        context['enrollment'] = self.enrollment
        context['resources'] = resources
        context['videos'] = [r for r in resources if r.tipo == Resource.Tipo.VIDEO]
        context['textos'] = [r for r in resources if r.tipo == Resource.Tipo.TEXTO]
        context['pdfs'] = [r for r in resources if r.tipo == Resource.Tipo.PDF]
        context['course_titulo'] = self.course.localized_titulo(lang)
        context['module_titulo'] = self.object.localized_titulo(lang)
        context['module_intro'] = self.object.localized_intro(lang)
        def pack(res_list):
            packed = []
            for r in res_list:
                packed.append({
                    'resource': r,
                    'titulo': r.localized_titulo(lang),
                    'texto': r.localized_texto(lang),
                    'embed_url': build_embed_url(r.video_ref) if r.tipo == Resource.Tipo.VIDEO else None,
                    'descargable': r.tipo == Resource.Tipo.PDF and is_s3_pdf_key(r.pdf_ref),
                })
            return packed
        context['texto_items'] = pack(context['textos'])
        context['pdf_items'] = pack(context['pdfs'])

        # Un solo vídeo: el publicado. El staff sin vídeo publicado ve el primero por order.
        videos = context['videos']
        published_videos = [v for v in videos if v.is_published]
        video = published_videos[0] if published_videos else (videos[0] if videos else None)
        context['video_item'] = pack([video])[0] if video else None
        # SPEC 14: aún no hay vídeo en uso y el primero se está procesando en Bunny.
        context['video_en_preparacion'] = video is not None and se_esta_preparando(video)

        entries = _module_entries(self.course, self.request.user, lang, self.enrollment)
        index = next(i for i, e in enumerate(entries) if e['module'].pk == self.object.pk)
        current = entries[index]
        context['num'] = current['num']
        context['completado'] = current['completado']
        context['no_publicado'] = current['no_publicado']
        context['prev_item'] = entries[index - 1] if index > 0 else None
        context['next_item'] = entries[index + 1] if index + 1 < len(entries) else None
        context['sheet_items'] = [
            {**entry, 'actual': i == index} for i, entry in enumerate(entries)
        ]
        return context