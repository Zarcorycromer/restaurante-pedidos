from django.contrib import admin

from .models import Categoria, DetalleOrden, Orden, Perfil, Producto, Restaurante


@admin.register(Restaurante)
class RestauranteAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'estado_plan', 'prueba_hasta', 'pagado_hasta', 'activo', 'creado')
    list_filter = ('activo',)
    search_fields = ('nombre', 'correo')


@admin.register(Perfil)
class PerfilAdmin(admin.ModelAdmin):
    list_display = ('usuario', 'restaurante')
    list_filter = ('restaurante',)
    search_fields = ('usuario__username',)


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'restaurante', 'icono')
    list_filter = ('restaurante',)


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'categoria', 'precio', 'disponible')
    list_filter = ('categoria__restaurante', 'categoria', 'disponible')
    search_fields = ('nombre',)


class DetalleInline(admin.TabularInline):
    model = DetalleOrden
    extra = 0


@admin.register(Orden)
class OrdenAdmin(admin.ModelAdmin):
    list_display = ('id', 'restaurante', 'mesa', 'tipo', 'mesero', 'cocinero', 'estado', 'creada')
    list_filter = ('restaurante', 'estado', 'tipo')
    inlines = [DetalleInline]