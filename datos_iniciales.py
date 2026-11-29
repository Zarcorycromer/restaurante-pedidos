from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone

from pedidos.models import Categoria, Orden, Perfil, Restaurante

hoy = timezone.localdate()

r, creado = Restaurante.objects.get_or_create(
    nombre='Casa Roja',
    defaults={
        'prueba_hasta': hoy + timedelta(days=30),
        'pagado_hasta': hoy + timedelta(days=365),
    },
)

Categoria.objects.filter(restaurante__isnull=True).update(restaurante=r)
Orden.objects.filter(restaurante__isnull=True).update(restaurante=r)
for u in User.objects.all():
    Perfil.objects.get_or_create(usuario=u, defaults={'restaurante': r})

print('Restaurante:', r.nombre, '| plan:', r.estado_plan)
print('Categorias:', Categoria.objects.filter(restaurante=r).count())
print('Ordenes:', Orden.objects.filter(restaurante=r).count())
print('Usuarios con perfil:', Perfil.objects.filter(restaurante=r).count())
print('Sin restaurante -> categorias:', Categoria.objects.filter(restaurante__isnull=True).count(),
      '| ordenes:', Orden.objects.filter(restaurante__isnull=True).count())