# -*- coding: utf-8 -*-
"""Tope de gasto y horario para lanzamientos largos con DeepSeek.

Antes de cada petición se reserva su coste máximo: si gastado + reservado no cabe en el tope, no se envía.
Lo gastado se apunta en un fichero, así que el tope vale también entre un lanzamiento y el siguiente.
"""
import json, os, threading, time
from datetime import datetime, timedelta, timezone
import deepseek as DS

ENTRADA, CACHE, SALIDA = 0.15e-6, 0.003e-6, 0.60e-6              # $ por token en tarifa barata, dic-2026
MARGEN = 10                                                      # minutos antes de la hora punta sin enviar nada


class Parada(Exception):
    """Hay que dejar de enviar: tope alcanzado, cuenta sin saldo o parada pedida."""


class Presupuesto:
    def __init__(self, ruta, tope, ahora=lambda: datetime.now(timezone.utc), dormir=time.sleep):
        self.ruta, self.tope, self.ahora, self.dormir = ruta, tope, ahora, dormir
        self.c, self.reservado, self.gastado, self.motivo = threading.Condition(), 0.0, 0.0, ""
        if os.path.exists(ruta):
            with open(ruta, encoding="utf-8") as f:
                for l in f:
                    try:
                        self.gastado += json.loads(l)["usd"]
                    except ValueError:                           # última línea a medias por un apagón
                        pass

    def parar(self, motivo):
        with self.c:
            self.motivo = self.motivo or motivo
            self.c.notify_all()

    def barato(self):
        t = self.ahora()
        return not (DS.hora_punta(t) or DS.hora_punta(t + timedelta(minutes=MARGEN)))

    def antes(self, caracteres, max_tokens):
        """Espera a la tarifa barata, reserva el coste máximo y lo devuelve."""
        maximo = caracteres / 2 * ENTRADA + max_tokens * SALIDA
        while True:
            while not self.barato() and not self.motivo:
                self.dormir(20)
            with self.c:
                if self.motivo:
                    raise Parada(self.motivo)
                if self.gastado + maximo > self.tope:
                    self.motivo = "tope de gasto alcanzado"
                    self.c.notify_all()
                    raise Parada(self.motivo)
                if self.gastado + self.reservado + maximo <= self.tope:
                    self.reservado += maximo
                    return maximo
                self.c.wait(5)                                   # cabe cuando terminen otras: se vuelve a mirar

    def despues(self, maximo, u=None, desconocido=False):
        """Cambia la reserva por el coste real. Si no se sabe (petición cortada), se apunta el máximo."""
        usd = maximo if desconocido else 0.0
        if u:
            hit = u.get("prompt_cache_hit_tokens", 0)
            usd = (u["prompt_tokens"] - hit) * ENTRADA + hit * CACHE + u["completion_tokens"] * SALIDA
            if DS.hora_punta(self.ahora()):
                usd *= 2
        with self.c:
            self.reservado -= maximo
            self.gastado += usd
            if usd:
                with open(self.ruta, "a", encoding="utf-8") as f:
                    f.write(json.dumps({"t": self.ahora().isoformat(timespec="seconds"), "usd": round(usd, 6),
                                        "estimado": desconocido}) + "\n")
            self.c.notify_all()
