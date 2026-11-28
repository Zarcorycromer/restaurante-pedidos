from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from datetime import datetime, timedelta

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Prefetch, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import CategoriaForm, ProductoForm
from .models import Categoria, DetalleOrden, Orden, Producto


def puede_cocinar(user):
    return user.is_superuser or user.groups.filter(name='Cocineros').exists()


def puede_servir(user):
    return user.is_superuser or user.groups.filter(name='Meseros').exists()

def puede_administrar(user):
    return user.is_superuser or user.groups.filter(name='Administradores').exists()


def ctx(request, **extra):
    extra['es_mesero'] = puede_servir(request.user)
    extra['es_cocinero'] = puede_cocinar(request.user)
    extra['es_admin'] = puede_administrar(request.user)
    return extra


def ordenes_base():
    return Orden.objects.select_related('mesero', 'cocinero').prefetch_related('detalles__producto')


@login_required
def inicio(request):
    user = request.user
    if puede_cocinar(user) and not user.is_superuser:
        return redirect('cocina')
    if puede_servir(user):
        return redirect('mesero')
    raise PermissionDenied


@login_required
def mesero(request):
    if not puede_servir(request.user):
        raise PermissionDenied
    ordenes = ordenes_base().exclude(
        estado__in=[Orden.Estado.ENTREGADO, Orden.Estado.CANCELADO]
    )
    return render(request, 'pedidos/mesero.html', ctx(request, ordenes=ordenes))


@login_required
def nueva_orden(request):
    if not puede_servir(request.user):
        raise PermissionDenied

    if request.method == 'POST':
        items = []
        for p in Producto.objects.filter(disponible=True):
            try:
                cant = int(request.POST.get(f'cant_{p.id}', 0))
            except ValueError:
                cant = 0
            if cant > 0:
                obs = request.POST.get(f'obs_{p.id}', '').strip()[:200]
                items.append((p, cant, obs))
 

        tipo = request.POST.get('tipo', Orden.Tipo.MESA)
        if tipo not in Orden.Tipo.values:
            tipo = Orden.Tipo.MESA
        mesa = request.POST.get('mesa', '').strip()

        if not items:
            messages.error(request, 'Agrega al menos un plato a la orden.')
        elif tipo == Orden.Tipo.MESA and not mesa:
            messages.error(request, 'Escribe el número de mesa.')
        else:
            with transaction.atomic():
                orden = Orden.objects.create(
                    mesa=mesa if tipo == Orden.Tipo.MESA else '',
                    tipo=tipo,
                    mesero=request.user,
                    observaciones=request.POST.get('observaciones', '').strip(),
                )
                DetalleOrden.objects.bulk_create([
                    DetalleOrden(orden=orden, producto=p, cantidad=c, observacion=o, precio_unitario=p.precio)
                    for p, c, o in items
                ])
 
            messages.success(request, f'Orden #{orden.pk} enviada a cocina.')
            return redirect('mesero')

    categorias = Categoria.objects.prefetch_related(
        Prefetch('productos', queryset=Producto.objects.filter(disponible=True))
    )
    return render(request, 'pedidos/nueva_orden.html', ctx(
        request, categorias=categorias, datos=request.POST if request.method == 'POST' else {}
    ))


@login_required
def cocina(request):
    if not puede_cocinar(request.user):
        raise PermissionDenied
    base = ordenes_base()
    return render(request, 'pedidos/cocina.html', ctx(
        request,
        pendientes=base.filter(estado=Orden.Estado.PENDIENTE),
        preparacion=base.filter(estado=Orden.Estado.PREPARACION),
        listas=base.filter(estado=Orden.Estado.LISTO),
    ))


@login_required
@require_POST
def tomar_orden(request, pk):
    if not puede_cocinar(request.user):
        raise PermissionDenied
    with transaction.atomic():
        orden = get_object_or_404(Orden.objects.select_for_update(), pk=pk)
        if orden.estado == Orden.Estado.PENDIENTE:
            orden.estado = Orden.Estado.PREPARACION
            orden.cocinero = request.user
            orden.save()
        else:
            messages.warning(request, f'La orden #{pk} ya fue tomada por otro cocinero.')
    return redirect('cocina')


@login_required
@require_POST
def orden_lista(request, pk):
    if not puede_cocinar(request.user):
        raise PermissionDenied
    orden = get_object_or_404(Orden, pk=pk)
    if orden.estado == Orden.Estado.PREPARACION:
        orden.estado = Orden.Estado.LISTO
        orden.save()
        orden.detalles.update(estado=DetalleOrden.Estado.LISTO)
    return redirect('cocina')


@login_required
@require_POST
def orden_entregada(request, pk):
    if not puede_servir(request.user):
        raise PermissionDenied
    orden = get_object_or_404(Orden, pk=pk)
    if orden.estado == Orden.Estado.LISTO:
        orden.estado = Orden.Estado.ENTREGADO
        orden.save()
    return redirect('mesero')


@login_required
@require_POST
def cancelar_orden(request, pk):
    if not (puede_servir(request.user) or puede_cocinar(request.user)):
        raise PermissionDenied
    orden = get_object_or_404(Orden, pk=pk)
    if orden.estado in (Orden.Estado.PENDIENTE, Orden.Estado.PREPARACION, Orden.Estado.LISTO):
        motivo = request.POST.get('motivo', '').strip() or 'Sin motivo'
        orden.estado = Orden.Estado.CANCELADO
        orden.motivo_cancelacion = f'{motivo} (por {request.user.get_username()})'[:200]
        orden.save()
        messages.info(request, f'Orden #{orden.pk} cancelada.')
    return redirect('inicio')


@login_required
@require_POST
def alternar_plato(request, pk):
    if not puede_cocinar(request.user):
        raise PermissionDenied
    detalle = get_object_or_404(DetalleOrden, pk=pk)
    if detalle.orden.estado == Orden.Estado.PREPARACION:
        if detalle.estado == DetalleOrden.Estado.PENDIENTE:
            detalle.estado = DetalleOrden.Estado.LISTO
        else:
            detalle.estado = DetalleOrden.Estado.PENDIENTE
        detalle.save()
    return redirect('cocina')

@login_required
def historial(request):
    user = request.user
    if not (puede_servir(user) or puede_cocinar(user)):
        raise PermissionDenied

    try:
        dia = datetime.strptime(request.GET.get('fecha', ''), '%Y-%m-%d').date()
    except ValueError:
        dia = timezone.localdate()

    ordenes = ordenes_base().filter(
        creada__date=dia,
        estado__in=[Orden.Estado.ENTREGADO, Orden.Estado.CANCELADO],
    )

    if not user.is_superuser:
        filtro = Q()
        if puede_servir(user):
            filtro |= Q(mesero=user)
        if puede_cocinar(user):
            filtro |= Q(cocinero=user)
        ordenes = ordenes.filter(filtro)

    ordenes = list(ordenes.order_by('-creada'))
    entregadas = [o for o in ordenes if o.estado == Orden.Estado.ENTREGADO]
    canceladas = len(ordenes) - len(entregadas)
    total_dia = sum(o.total for o in entregadas)

    return render(request, 'pedidos/historial.html', ctx(
        request,
        ordenes=ordenes,
        dia=dia,
        hoy=timezone.localdate(),
        n_entregadas=len(entregadas),
        n_canceladas=canceladas,
        total_dia=total_dia,
    ))

@login_required
def menu_admin(request):
    if not puede_administrar(request.user):
        raise PermissionDenied
    categorias = Categoria.objects.prefetch_related('productos')
    return render(request, 'pedidos/menu.html', ctx(request, categorias=categorias))


@login_required
def producto_form(request, pk=None):
    if not puede_administrar(request.user):
        raise PermissionDenied
    producto = get_object_or_404(Producto, pk=pk) if pk else None
    form = ProductoForm(request.POST or None, instance=producto)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Plato guardado.')
        return redirect('menu_admin')
    return render(request, 'pedidos/form_simple.html', ctx(
        request, form=form,
        titulo='Editar plato' if producto else 'Nuevo plato',
        icono='bi-egg-fried',
    ))


@login_required
def categoria_form(request, pk=None):
    if not puede_administrar(request.user):
        raise PermissionDenied
    categoria = get_object_or_404(Categoria, pk=pk) if pk else None
    form = CategoriaForm(request.POST or None, instance=categoria)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Categoría guardada.')
        return redirect('menu_admin')
    return render(request, 'pedidos/form_simple.html', ctx(
        request, form=form,
        titulo='Editar categoría' if categoria else 'Nueva categoría',
        icono='bi-tags-fill',
    ))


@login_required
@require_POST
def alternar_producto(request, pk):
    if not (puede_administrar(request.user) or puede_cocinar(request.user)):
        raise PermissionDenied
    producto = get_object_or_404(Producto, pk=pk)
    producto.disponible = not producto.disponible
    producto.save()
    if puede_administrar(request.user) and request.POST.get('volver') != 'disp':
        return redirect('menu_admin')
    return redirect('disponibilidad')

@login_required
def disponibilidad(request):
    if not (puede_administrar(request.user) or puede_cocinar(request.user)):
        raise PermissionDenied
    categorias = Categoria.objects.prefetch_related('productos')
    return render(request, 'pedidos/disponibilidad.html', ctx(request, categorias=categorias))

def leer_fecha(texto, defecto):
    try:
        return datetime.strptime(texto, '%Y-%m-%d').date()
    except ValueError:
        return defecto


def con_porcentaje(filas, clave='total'):
    filas = list(filas)
    mayor = max((f[clave] for f in filas), default=0)
    for f in filas:
        f['pct'] = int(f[clave] * 100 / mayor) if mayor else 0
    return filas


@login_required
def cuenta(request, pk):
    if not (puede_servir(request.user) or puede_administrar(request.user)):
        raise PermissionDenied
    orden = get_object_or_404(ordenes_base(), pk=pk)
    return render(request, 'pedidos/cuenta.html', ctx(request, o=orden))


@login_required
def ventas(request):
    if not puede_administrar(request.user):
        raise PermissionDenied

    hoy = timezone.localdate()
    desde = leer_fecha(request.GET.get('desde', ''), hoy)
    hasta = leer_fecha(request.GET.get('hasta', ''), hoy)
    if desde > hasta:
        desde, hasta = hasta, desde

    importe = ExpressionWrapper(
        F('cantidad') * F('precio_unitario'),
        output_field=DecimalField(max_digits=12, decimal_places=2),
    )
    detalles = DetalleOrden.objects.filter(
        orden__estado=Orden.Estado.ENTREGADO,
        orden__creada__date__range=(desde, hasta),
    )
    ordenes = Orden.objects.filter(creada__date__range=(desde, hasta))
    n_ordenes = ordenes.filter(estado=Orden.Estado.ENTREGADO).count()
    n_canceladas = ordenes.filter(estado=Orden.Estado.CANCELADO).count()

    total = detalles.aggregate(t=Sum(importe))['t'] or 0
    promedio = total / n_ordenes if n_ordenes else 0

    por_mesero = con_porcentaje(
        detalles.values(mesero=F('orden__mesero__username'))
        .annotate(total=Sum(importe), ordenes=Count('orden', distinct=True))
        .order_by('-total')
    )
    por_dia = list(
        detalles.annotate(dia=TruncDate('orden__creada'))
        .values('dia')
        .annotate(total=Sum(importe), ordenes=Count('orden', distinct=True))
        .order_by('-dia')
    )
    top_platos = list(
        detalles.values(plato=F('producto__nombre'))
        .annotate(cant=Sum('cantidad'), total=Sum(importe))
        .order_by('-cant', 'plato')[:10]
    )

    return render(request, 'pedidos/ventas.html', ctx(
        request,
        desde=desde, hasta=hasta, hoy=hoy,
        hace7=hoy - timedelta(days=6),
        inicio_mes=hoy.replace(day=1),
        total=total, promedio=promedio,
        n_ordenes=n_ordenes, n_canceladas=n_canceladas,
        por_mesero=por_mesero, por_dia=por_dia, top_platos=top_platos,
    ))