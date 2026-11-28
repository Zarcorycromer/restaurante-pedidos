from django import forms

from .models import Categoria, Producto


class CategoriaForm(forms.ModelForm):
    class Meta:
        model = Categoria
        fields = ['nombre', 'icono']
        labels = {'nombre': 'Nombre', 'icono': 'Icono (Bootstrap Icons)'}
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'icono': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'bi-cup-straw'}),
        }


class ProductoForm(forms.ModelForm):
    class Meta:
        model = Producto
        fields = ['categoria', 'nombre', 'precio', 'disponible']
        labels = {
            'categoria': 'Categoría',
            'nombre': 'Nombre del plato',
            'precio': 'Precio',
            'disponible': 'Disponible (se puede pedir)',
        }
        widgets = {
            'categoria': forms.Select(attrs={'class': 'form-select'}),
            'nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'precio': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'disponible': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }