from django.contrib import admin
from .models import Categoria, Producto, Orden, DetalleOrden


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'icono')


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'categoria', 'precio', 'disponible')
    list_filter = ('categoria', 'disponible')
    search_fields = ('nombre',)


class DetalleInline(admin.TabularInline):
    model = DetalleOrden
    extra = 0


@admin.register(Orden)
class OrdenAdmin(admin.ModelAdmin):
    list_display = ('id', 'mesa', 'tipo', 'mesero', 'cocinero', 'estado', 'creada')
    list_filter = ('estado', 'tipo')
    inlines = [DetalleInline]