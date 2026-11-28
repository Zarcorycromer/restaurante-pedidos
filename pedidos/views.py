from django.contrib import messages
from django.contrib.auth import get_user_model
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

def es_de_grupo(user, nombre):
    return user.groups.filter(name=nombre).exists()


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
    if puede_administrar(user):
        return redirect('ventas')
    if puede_cocinar(user):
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
    return render(request, 'pedidos/mesero.html', ctx(
        request, ordenes=ordenes, alertas=es_de_grupo(request.user, 'meseros')
    ))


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
    cocineros = []
    if puede_administrar(request.user):
        cocineros = get_user_model().objects.filter(groups__name='Cocineros').order_by('username')
    return render(request, 'pedidos/cocina.html', ctx(
        request,
        pendientes=base.filter(estado=Orden.Estado.PENDIENTE),
        preparacion=base.filter(estado=Orden.Estado.PREPARACION),
        listas=base.filter(estado=Orden.Estado.LISTO),
        alertas=es_de_grupo(request.user, 'Cocineros'),
        cocineros=cocineros,
    ))


@login_required
@require_POST
def tomar_orden(request, pk):
    if not puede_cocinar(request.user):
        raise PermissionDenied
    with transaction.atomic():
        orden = get_object_or_404(Orden.objects.select_for_update(), pk=pk)
        if orden.estado != Orden.Estado.PENDIENTE:
            messages.warning(request, f'La orden #{pk} ya fue tomada por otro cocinero.')
        elif orden.cocinero_id and orden.cocinero_id != request.user.id:
            nombre = orden.cocinero.get_full_name() or orden.cocinero.get_username()
            messages.warning(request, f'La orden #{pk} está asignada a {nombre}.')
        else:
            orden.estado = Orden.Estado.PREPARACION
            orden.cocinero = request.user
            orden.save()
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

@login_required
def editar_orden(request, pk):
    user = request.user
    editables = (Orden.Estado.PENDIENTE, Orden.Estado.PREPARACION)
    orden = get_object_or_404(ordenes_base(), pk=pk)

    if not (puede_administrar(user) or (puede_servir(user) and orden.mesero_id == user.id)):
        raise PermissionDenied
    if orden.estado not in editables:
        messages.warning(request, f'La orden #{pk} ya no se puede modificar.')
        return redirect('inicio')

    if request.method == 'POST':
        with transaction.atomic():
            orden = get_object_or_404(Orden.objects.select_for_update(), pk=pk)
            if orden.estado not in editables:
                messages.warning(request, f'La orden #{pk} ya no se puede modificar.')
                return redirect('inicio')

            en_prep = orden.estado == Orden.Estado.PREPARACION
            actuales = {d.producto_id: d for d in orden.detalles.select_related('producto')}
            productos = Producto.objects.filter(Q(disponible=True) | Q(id__in=list(actuales)))

            crear, actualizar, quitar, cambios = [], [], [], []
            total_platos = 0
            error = ''

            for p in productos:
                try:
                    cant = int(request.POST.get(f'cant_{p.id}', 0))
                except ValueError:
                    cant = 0
                cant = max(0, min(cant, 99))
                obs = request.POST.get(f'obs_{p.id}', '').strip()[:200]
                d = actuales.get(p.id)

                if d is None:
                    if cant > 0:
                        crear.append(DetalleOrden(
                            orden=orden, producto=p, cantidad=cant,
                            observacion=obs, precio_unitario=p.precio,
                        ))
                        cambios.append(f'+{cant} {p.nombre}')
                        total_platos += cant
                    continue

                if cant < d.cantidad and en_prep:
                    error = f'«{p.nombre}» ya está en preparación: no se puede quitar ni bajar la cantidad.'
                    break
                if cant == 0:
                    quitar.append(d)
                    cambios.append(f'quitó {p.nombre}')
                    continue

                total_platos += cant
                tocado = False
                if cant != d.cantidad:
                    dif = cant - d.cantidad
                    cambios.append(f'{dif:+d} {p.nombre}')
                    if dif > 0 and d.estado == DetalleOrden.Estado.LISTO:
                        d.estado = DetalleOrden.Estado.PENDIENTE
                    d.cantidad = cant
                    tocado = True
                if obs != d.observacion:
                    cambios.append(f'nota de {p.nombre}: {obs or "sin nota"}')
                    d.observacion = obs
                    tocado = True
                if tocado:
                    actualizar.append(d)

            tipo = request.POST.get('tipo', orden.tipo)
            if tipo not in Orden.Tipo.values:
                tipo = orden.tipo
            mesa = request.POST.get('mesa', '').strip()[:20] if tipo == Orden.Tipo.MESA else ''
            nota = request.POST.get('observaciones', '').strip()

            if not error and tipo == Orden.Tipo.MESA and not mesa:
                error = 'Escribe el número de mesa.'
            if not error and total_platos == 0:
                error = 'La orden no puede quedar vacía. Si no va, cancélala.'
            if error:
                messages.error(request, error)
                return redirect('editar_orden', pk=pk)

            if tipo != orden.tipo or mesa != orden.mesa:
                cambios.append('ahora es para llevar' if tipo == Orden.Tipo.LLEVAR else f'ahora es mesa {mesa}')
            if nota != orden.observaciones:
                cambios.append('nota general actualizada')
            if not cambios:
                messages.info(request, 'No hiciste cambios.')
                return redirect('mesero')

            if quitar:
                DetalleOrden.objects.filter(pk__in=[d.pk for d in quitar]).delete()
            for d in actualizar:
                d.save()
            if crear:
                DetalleOrden.objects.bulk_create(crear)

            hora = timezone.localtime().strftime('%H:%M')
            linea = f'{hora} · {user.get_username()}: ' + '; '.join(cambios)
            orden.cambios = (orden.cambios + '\n' + linea).strip()
            orden.tipo = tipo
            orden.mesa = mesa
            orden.observaciones = nota
            orden.save()

        messages.success(request, f'Orden #{pk} modificada. La cocina verá los cambios.')
        return redirect('mesero')

    actuales = {d.producto_id: d for d in orden.detalles.all()}
    en_prep = orden.estado == Orden.Estado.PREPARACION
    categorias = list(Categoria.objects.prefetch_related(
        Prefetch('productos', queryset=Producto.objects.filter(
            Q(disponible=True) | Q(id__in=list(actuales))
        ))
    ))
    for c in categorias:
        for p in c.productos.all():
            d = actuales.get(p.id)
            p.cant_actual = d.cantidad if d else 0
            p.obs_actual = d.observacion if d else ''
            p.cant_min = d.cantidad if (d and en_prep) else 0

    return render(request, 'pedidos/nueva_orden.html', ctx(
        request,
        categorias=categorias,
        orden=orden,
        datos={'tipo': orden.tipo, 'mesa': orden.mesa, 'observaciones': orden.observaciones},
    ))

@login_required
@require_POST
def asignar_orden(request, pk):
    if not puede_administrar(request.user):
        raise PermissionDenied
    with transaction.atomic():
        orden = get_object_or_404(Orden.objects.select_for_update(), pk=pk)
        if orden.estado != Orden.Estado.PENDIENTE:
            messages.warning(request, f'La orden #{pk} ya no está pendiente: no se puede asignar.')
            return redirect('cocina')

        destino = request.POST.get('cocinero', '').strip()
        if not destino:
            orden.cocinero = None
            orden.save()
            messages.info(request, f'Orden #{pk} sin asignar: cualquier cocinero puede tomarla.')
        elif destino.isdigit():
            cocinero = get_object_or_404(
                get_user_model(), pk=int(destino), groups__name='Cocineros'
            )
            orden.cocinero = cocinero
            orden.save()
            messages.success(request, f'Orden #{pk} asignada a {cocinero.get_username()}.')
    return redirect('cocina')