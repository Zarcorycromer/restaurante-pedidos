from django.urls import path

from . import views

urlpatterns = [
    path('', views.inicio, name='inicio'),
    path('mesero/', views.mesero, name='mesero'),
    path('mesero/nueva/', views.nueva_orden, name='nueva_orden'),
    path('cocina/', views.cocina, name='cocina'),
    path('historial/', views.historial, name='historial'),
    path('orden/<int:pk>/cuenta/', views.cuenta, name='cuenta'),
    path('orden/<int:pk>/editar/', views.editar_orden, name='editar_orden'),
    path('ventas/', views.ventas, name='ventas'),
    path('agotados/', views.disponibilidad, name='disponibilidad'),
    path('menu/', views.menu_admin, name='menu_admin'),
    path('menu/plato/nuevo/', views.producto_form, name='producto_nuevo'),
    path('menu/plato/<int:pk>/editar/', views.producto_form, name='producto_editar'),
    path('menu/plato/<int:pk>/alternar/', views.alternar_producto, name='producto_alternar'),
    path('menu/categoria/nueva/', views.categoria_form, name='categoria_nueva'),
    path('menu/categoria/<int:pk>/editar/', views.categoria_form, name='categoria_editar'),
    path('orden/<int:pk>/tomar/', views.tomar_orden, name='tomar_orden'),
    path('orden/<int:pk>/asignar/', views.asignar_orden, name='asignar_orden'),
    path('orden/<int:pk>/lista/', views.orden_lista, name='orden_lista'),
    path('orden/<int:pk>/entregada/', views.orden_entregada, name='orden_entregada'),
    path('orden/<int:pk>/cancelar/', views.cancelar_orden, name='cancelar_orden'),
    path('plato/<int:pk>/alternar/', views.alternar_plato, name='alternar_plato'),
]