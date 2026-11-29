from django.conf import settings
from django.db import models
from django.utils import timezone


class Restaurante(models.Model):
    nombre = models.CharField(max_length=100)
    correo = models.EmailField(blank=True)
    creado = models.DateTimeField(auto_now_add=True)
    prueba_hasta = models.DateField(null=True, blank=True)
    pagado_hasta = models.DateField(null=True, blank=True)
    activo = models.BooleanField(default=True, help_text='Desmarcar para suspender el acceso.')

    class Meta:
        ordering = ['nombre']

    def __str__(self):
        return self.nombre

    @property
    def estado_plan(self):
        hoy = timezone.localdate()
        if not self.activo:
            return 'suspendido'
        if self.pagado_hasta and self.pagado_hasta >= hoy:
            return 'activo'
        if self.prueba_hasta and self.prueba_hasta >= hoy:
            return 'prueba'
        return 'vencido'

    @property
    def puede_usar(self):
        return self.estado_plan in ('activo', 'prueba')

    @property
    def dias_restantes(self):
        fechas = [f for f in (self.prueba_hasta, self.pagado_hasta) if f]
        if not fechas:
            return 0
        return max((max(fechas) - timezone.localdate()).days, 0)


class Perfil(models.Model):
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='perfil'
    )
    restaurante = models.ForeignKey(
        Restaurante, on_delete=models.CASCADE, related_name='empleados'
    )

    def __str__(self):
        return f'{self.usuario} · {self.restaurante}'


class Categoria(models.Model):
    restaurante = models.ForeignKey(
        Restaurante, on_delete=models.PROTECT, null=True, related_name='categorias'
    )
    nombre = models.CharField(max_length=60)
    icono = models.CharField(
        max_length=40, default='bi-egg-fried',
        help_text='Nombre de icono de Bootstrap Icons, ej: bi-cup-hot'
    )

    class Meta:
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


class Producto(models.Model):
    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT, related_name='productos')
    nombre = models.CharField(max_length=100)
    precio = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    disponible = models.BooleanField(default=True)

    class Meta:
        ordering = ['categoria', 'nombre']

    def __str__(self):
        return self.nombre


class Orden(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = 'PEN', 'Pendiente'
        PREPARACION = 'PRE', 'En preparación'
        LISTO = 'LIS', 'Listo'
        ENTREGADO = 'ENT', 'Entregado'
        CANCELADO = 'CAN', 'Cancelado'

    class Tipo(models.TextChoices):
        MESA = 'MES', 'En mesa'
        LLEVAR = 'LLE', 'Para llevar'

    restaurante = models.ForeignKey(
        Restaurante, on_delete=models.PROTECT, null=True, related_name='ordenes'
    )
    mesa = models.CharField(max_length=20, blank=True)
    tipo = models.CharField(max_length=3, choices=Tipo.choices, default=Tipo.MESA)
    mesero = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='ordenes_registradas'
    )
    cocinero = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='ordenes_preparadas'
    )
    estado = models.CharField(max_length=3, choices=Estado.choices, default=Estado.PENDIENTE)
    observaciones = models.TextField(blank=True)
    motivo_cancelacion = models.CharField(max_length=200, blank=True)
    cambios = models.TextField(blank=True)
    creada = models.DateTimeField(auto_now_add=True)
    actualizada = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['creada']

    def __str__(self):
        return f'Orden #{self.pk} - {self.mesa or self.get_tipo_display()}'

    @property
    def total(self):
        return sum(d.subtotal for d in self.detalles.all())

    @property
    def ultimo_cambio(self):
        if not self.cambios:
            return ''
        return self.cambios.strip().split('\n')[-1]


class DetalleOrden(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = 'PEN', 'Pendiente'
        LISTO = 'LIS', 'Listo'

    orden = models.ForeignKey(Orden, on_delete=models.CASCADE, related_name='detalles')
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT)
    cantidad = models.PositiveIntegerField(default=1)
    observacion = models.CharField(max_length=200, blank=True)
    precio_unitario = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    estado = models.CharField(max_length=3, choices=Estado.choices, default=Estado.PENDIENTE)

    def __str__(self):
        return f'{self.cantidad} x {self.producto.nombre}'

    @property
    def subtotal(self):
        return self.cantidad * self.precio_unitario