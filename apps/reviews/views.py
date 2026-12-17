from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.shortcuts import redirect
from django.urls import reverse, reverse_lazy
from django.views.generic import FormView

from .forms import ReviewForm
from .services import (
    aviso_sin_permiso,
    contexto_opinion,
    puede_enviar,
    puede_opinar,
    ultima_opinion,
)


class OpinionView(LoginRequiredMixin, FormView):
    """Pantalla 10 · Tu opinión."""

    form_class = ReviewForm
    template_name = 'reviews/opinion.html'
    success_url = reverse_lazy('reviews:opinion')

    def get(self, request, *args, **kwargs):
        if self._sin_nada_que_ver():
            messages.info(request, aviso_sin_permiso())
            return self._ir_al_perfil()
        return super().get(request, *args, **kwargs)

    @transaction.atomic
    def post(self, request, *args, **kwargs):
        # Bloquea al usuario: dos envíos simultáneos no pueden crear dos pendientes.
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        if not puede_enviar(request.user):
            return self._rechazar_envio()
        return super().post(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['puede_enviar'] = puede_enviar(self.request.user)
        return kwargs

    def form_valid(self, form):
        form.instance.user = self.request.user
        form.save()
        messages.success(
            self.request,
            'Recibimos tu opinión. El equipo la revisará antes de publicarla.',
        )
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(contexto_opinion(self.request.user))
        return context

    def _rechazar_envio(self):
        if puede_opinar(self.request.user):
            messages.error(self.request, 'Ya tienes una opinión en revisión.')
        else:
            messages.error(self.request, aviso_sin_permiso())
            if self._sin_nada_que_ver():
                return self._ir_al_perfil()
        return redirect(self.success_url)

    def _sin_nada_que_ver(self):
        """Sin permiso ni opiniones previas: la pantalla no tiene nada que mostrar."""
        user = self.request.user
        return not puede_opinar(user) and ultima_opinion(user) is None

    @staticmethod
    def _ir_al_perfil():
        return redirect(f"{reverse('accounts:profile')}#opinion")
