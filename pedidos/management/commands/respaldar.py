import gzip
import os
import shutil
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Crea una copia de seguridad de la base de datos y borra las más antiguas.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dias', type=int, default=14,
            help='Cuántos días conservar los respaldos (por defecto 14)',
        )

    def handle(self, *args, **opciones):
        db = settings.DATABASES['default']
        carpeta = Path(os.environ.get('BACKUP_DIR', settings.BASE_DIR / 'respaldos'))
        carpeta.mkdir(parents=True, exist_ok=True)
        sello = datetime.now().strftime('%Y%m%d_%H%M%S')

        if db['ENGINE'].endswith('sqlite3'):
            plano = carpeta / f'respaldo_{sello}.sqlite3'
            origen = sqlite3.connect(db['NAME'])
            copia = sqlite3.connect(plano)
            with copia:
                origen.backup(copia)
            copia.close()
            origen.close()
            destino = Path(f'{plano}.gz')
            with open(plano, 'rb') as f_in, gzip.open(destino, 'wb') as f_out:
                shutil.copyfileobj(f_in, f_out)
            plano.unlink()

        elif 'postgresql' in db['ENGINE']:
            destino = carpeta / f'respaldo_{sello}.sql.gz'
            entorno = {**os.environ, 'PGPASSWORD': db.get('PASSWORD', '')}
            comando = [
                'pg_dump',
                '-h', db.get('HOST') or 'localhost',
                '-p', str(db.get('PORT') or 5432),
                '-U', db.get('USER', ''),
                db['NAME'],
            ]
            try:
                proceso = subprocess.run(comando, env=entorno, capture_output=True, check=True)
            except FileNotFoundError:
                raise CommandError('No se encontró pg_dump. Instala el cliente de PostgreSQL.')
            except subprocess.CalledProcessError as e:
                raise CommandError('pg_dump falló: ' + e.stderr.decode(errors='ignore'))
            with gzip.open(destino, 'wb') as f:
                f.write(proceso.stdout)

        else:
            raise CommandError('Motor de base de datos no soportado.')

        limite = datetime.now().timestamp() - opciones['dias'] * 86400
        borrados = 0
        for archivo in carpeta.glob('respaldo_*'):
            if archivo.is_file() and archivo.stat().st_mtime < limite:
                archivo.unlink()
                borrados += 1

        kb = destino.stat().st_size // 1024
        self.stdout.write(self.style.SUCCESS(
            f'Respaldo creado: {destino} ({kb} KB). Respaldos antiguos borrados: {borrados}'
        ))