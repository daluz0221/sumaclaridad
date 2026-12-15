/* Datos de ejemplo de la maqueta (no es backend). Títulos según brief §2.1. */
window.JAP = {
  course: { slug: 'jefes-a-punto', es: 'Jefes a Punto', en: 'Jefes a Punto' },
  student: { name: 'Ana Pérez (ejemplo)', email: 'ana@ejemplo.com' },
  modules: [
    { n: 1, slug: 'bienvenida',   es: 'Bienvenida e introducción',            en: 'Welcome and introduction' },
    { n: 2, slug: 'comunicacion', es: 'Comunicación con el equipo',           en: 'Communicating with the team' },
    { n: 3, slug: 'delegacion',   es: 'Delegación efectiva',                  en: 'Effective delegation' },
    { n: 4, slug: 'feedback',     es: 'Feedback y conversaciones difíciles',  en: 'Feedback and difficult conversations' },
    { n: 5, slug: 'prioridades',  es: 'Prioridades y gestión del tiempo',     en: 'Priorities and time management' },
    { n: 6, slug: 'cierre',       es: 'Cierre y plan de acción',              en: 'Closing and action plan' }
  ],
  /* Qué módulos marcó el administrador como completados, por estado de la maqueta */
  completedByState: {
    pendientes: [],
    algunos: ['bienvenida', 'comunicacion'],
    todos: ['bienvenida', 'comunicacion', 'delegacion', 'feedback', 'prioridades', 'cierre']
  }
};
