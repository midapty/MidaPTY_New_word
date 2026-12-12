/*
 * Las pantallas del cobro del chofer (dcasa_cobro_entrega). Sin dependencias: la página lleva su propia política de
 * contenido (ver controllers/cobro.py).
 *
 * EL NAVEGADOR NUNCA MARCA UN PAGO. Aquí solo se piden dos cosas al servidor (abrir el cobro y mandar la solicitud de
 * Yappy) y se MIRA el estado (`…/estado`), que el servidor lee de la pasarela. El monto no viaja: lo calcula el servidor.
 * `eventSuccess` del botón de Yappy solo cambia lo que se ve; lo único que paga es el aviso firmado de Yappy (o la
 * consulta a Tilopay) en el servidor.
 */
(function () {
    'use strict';

    const raiz = document.getElementById('o_cobro');
    if (!raiz) {
        return;
    }
    const modo = raiz.dataset.modo;
    const csrf = (document.querySelector('meta[name="dcasa-csrf"]') || {}).content || '';
    const aviso = document.getElementById('o_cobro_aviso');
    const SEGUNDOS_ENTRE_CONSULTAS = 4;
    // El único host que responde en producción es el de la tabla de Yappy; el otro es el de pruebas.
    const SCRIPTS_PERMITIDOS = {
        'bt-cdn.yappy.cloud': '/v1/cdn/web-component-btn-yappy.js',
        'bt-cdn-uat.yappycloud.com': '/v1/cdn/web-component-btn-yappy.js',
    };
    const MENSAJES = {
        generico: 'No pudimos mandar el cobro ahora. Intenta de nuevo en un momento o cobra de otra forma.',
        celular: 'Escribe el celular de Yappy del cliente: 8 números, sin el +507 (por ejemplo 6123 4567).',
        confirma: 'Primero confirma con el cliente que ese es el celular de su app de Yappy.',
        sinLinea: 'Yappy no está disponible ahora. Intenta de nuevo en un rato o cobra de otra forma.',
        sinScript: 'No se pudo cargar el botón de Yappy. Revisa tu conexión e intenta de nuevo.',
        esperando: 'Pídele al cliente que abra su app de Yappy y apruebe: tiene 5 minutos. No cierres esta pantalla.',
        termino: 'Yappy dice que salió bien. Estamos esperando la confirmación: entrega solo cuando veas PAGADO.',
        EXPIRED: 'La solicitud venció (dura 5 minutos). Puedes mandar otra.',
        FAILED: 'Yappy no pudo completar el cobro. Puedes intentarlo otra vez.',
        DENIED: 'Yappy no aprobó el cobro. Puedes intentarlo otra vez.',
        CANCELLED: 'El cliente canceló el cobro en su app. Puedes intentarlo otra vez.',
    };

    function decir(texto) {
        if (aviso) {
            aviso.textContent = texto || '';
        }
    }

    async function enviar(url, cuerpo) {
        const respuesta = await fetch(url, {
            method: 'POST', credentials: 'same-origin', cache: 'no-store',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(Object.assign({}, cuerpo || {}, {csrf: csrf})),
        });
        let datos = {};
        try {
            datos = await respuesta.json();
        } catch (error) {
            datos = {};
        }
        return {ok: respuesta.ok, estado: respuesta.status, datos: datos};
    }

    async function consultar(url) {
        const respuesta = await fetch(url, {credentials: 'same-origin', cache: 'no-store'});
        if (!respuesta.ok) {
            return null;
        }
        return respuesta.json();
    }

    /** El celular de Panamá sin prefijo (8 números), o null. La misma regla del servidor. */
    function celularDeYappy(texto) {
        if (typeof texto !== 'string' || texto.length > 40) {
            return null;
        }
        let digitos = texto.replace(/[\s\-().]/g, '');
        for (const prefijo of ['+507', '00507', '507']) {
            if (digitos.startsWith(prefijo) && digitos.length === prefijo.length + 8) {
                digitos = digitos.slice(prefijo.length);
                break;
            }
        }
        return /^[2-9][0-9]{7}$/.test(digitos) ? digitos : null;
    }

    function minutos(segundos) {
        const m = Math.floor(segundos / 60);
        const s = String(segundos % 60).padStart(2, '0');
        return m + ':' + s;
    }

    // --- Mirar el estado (lo usan la pantalla de estado y la de Yappy una vez mandada la solicitud) ---------------

    let reloj = null;
    let temporizador = null;

    function pintar(pantalla) {
        const caja = document.getElementById('o_cobro_resultado');
        if (!caja || !caja.querySelector('#o_cobro_titulo')) {
            return;
        }
        caja.className = 'cobro-resultado ' + pantalla.tono;
        caja.querySelector('#o_cobro_titulo').textContent = (pantalla.estado === 'pagado' && pantalla.titulo === 'PAGADO'
            ? '✔ ' : '') + pantalla.titulo;
        caja.querySelector('#o_cobro_detalle').textContent = pantalla.detalle;
    }

    function cuentaAtras(segundos) {
        const lugar = document.getElementById('o_cobro_quedan');
        window.clearInterval(reloj);
        if (!lugar || !segundos) {
            return;
        }
        let restan = segundos;
        const poner = () => {
            lugar.textContent = restan > 0 ? 'Quedan ' + minutos(restan) : 'Se acabó el tiempo';
        };
        poner();
        reloj = window.setInterval(() => {
            restan = Math.max(restan - 1, 0);
            poner();
        }, 1000);
    }

    function vigilar(url, alTerminar) {
        window.clearInterval(temporizador);
        const preguntar = async () => {
            let pantalla = null;
            try {
                pantalla = await consultar(url);
            } catch (error) {
                decir('Sin conexión. Cuando vuelva, esta pantalla se pone al día sola; no entregues sin ver PAGADO.');
                return;
            }
            if (!pantalla) {
                return;
            }
            decir('');
            pintar(pantalla);
            if (pantalla.final) {
                window.clearInterval(temporizador);
                window.clearInterval(reloj);
                alTerminar(pantalla);
            }
        };
        temporizador = window.setInterval(preguntar, SEGUNDOS_ENTRE_CONSULTAS * 1000);
        preguntar();
    }

    // --- Pantalla de estado -------------------------------------------------------------------------------------------

    function pantallaDeEstado() {
        const inicial = raiz.dataset.estado;
        const quedan = document.getElementById('o_cobro_quedan');
        cuentaAtras(quedan ? parseInt(quedan.dataset.quedan, 10) : 0);
        if (inicial === 'abierto' || inicial === 'esperando') {
            vigilar(raiz.dataset.estadoUrl, () => window.location.reload());
        }
        const cancelar = document.getElementById('o_cobro_cancelar');
        if (cancelar) {
            cancelar.addEventListener('click', async () => {
                cancelar.disabled = true;
                try {
                    const r = await enviar(raiz.dataset.cancelarUrl, {});
                    if (r.ok && r.datos.ok) {
                        window.location.reload();
                        return;
                    }
                    decir(r.datos.mensaje || MENSAJES.generico);
                } catch (error) {
                    decir(MENSAJES.generico);
                }
                cancelar.disabled = false;
            });
        }
        const copiar = document.getElementById('o_cobro_copiar');
        if (copiar) {
            copiar.addEventListener('click', async () => {
                const enlace = raiz.dataset.enlace || '';
                try {
                    await navigator.clipboard.writeText(enlace);
                    decir('Enlace copiado.');
                } catch (error) {
                    const campo = document.createElement('textarea');
                    campo.value = enlace;
                    document.body.appendChild(campo);
                    campo.select();
                    document.execCommand('copy');
                    campo.remove();
                    decir('Enlace copiado.');
                }
            });
        }
    }

    // --- Pantalla de tarjeta ------------------------------------------------------------------------------------------

    function pantallaDeTarjeta() {
        const boton = document.getElementById('o_cobro_generar');
        boton.addEventListener('click', async () => {
            boton.disabled = true;
            decir('');
            try {
                const r = await enviar(raiz.dataset.nuevo, {metodo: 'tarjeta'});
                if (r.datos.url && (r.ok || r.estado === 409)) {
                    window.location.assign(r.datos.url);
                    return;
                }
                decir(r.datos.error || MENSAJES.generico);
            } catch (error) {
                decir(MENSAJES.generico);
            }
            boton.disabled = false;
        });
    }

    // --- Pantalla de Yappy --------------------------------------------------------------------------------------------

    function scriptPermitido(url) {
        try {
            const u = new URL(url);
            return u.protocol === 'https:' && SCRIPTS_PERMITIDOS[u.hostname] === u.pathname;
        } catch (error) {
            return false;
        }
    }

    let cargaEnVuelo = null;

    function cargarScriptDeYappy(url) {
        if (window.customElements.get('btn-yappy') !== undefined) {
            return Promise.resolve(true);
        }
        if (!scriptPermitido(url)) {
            return Promise.resolve(false);
        }
        cargaEnVuelo = cargaEnVuelo || new Promise((resolver) => {
            window.customElements.whenDefined('btn-yappy').then(() => resolver(true));
            const etiqueta = document.createElement('script');
            etiqueta.type = 'module';
            etiqueta.src = url;
            etiqueta.addEventListener('error', () => resolver(false));
            document.head.appendChild(etiqueta);
            window.setTimeout(() => resolver(false), 12000);
        }).then((salio) => {
            if (!salio) {
                cargaEnVuelo = null;
            }
            return salio;
        });
        return cargaEnVuelo;
    }

    function pantallaDeYappy() {
        const contenedor = document.getElementById('o_cobro_yappy');
        const campo = document.getElementById('o_cobro_celular');
        const confirma = document.getElementById('o_cobro_confirma');
        const estado = {boton: null, enviado: false, enMarcha: false, resultado: ''};

        const listo = () => !!confirma.checked && !!celularDeYappy(campo.value);
        const refrescar = () => contenedor.setAttribute('aria-disabled', listo() ? 'false' : 'true');
        confirma.addEventListener('change', refrescar);
        campo.addEventListener('input', refrescar);
        refrescar();

        function crearBoton() {
            contenedor.replaceChildren();
            const boton = document.createElement('btn-yappy');
            boton.setAttribute('theme', 'dark');
            estado.boton = boton;
            estado.enviado = false;
            boton.addEventListener('eventClick', () => alPulsar(boton));
            boton.addEventListener('eventSuccess', () => {
                if (boton === estado.boton) {
                    decir(MENSAJES.termino);
                }
            });
            boton.addEventListener('eventError', (evento) => {
                if (boton !== estado.boton) {
                    return;
                }
                if (!estado.enviado) {
                    decir(MENSAJES.sinLinea);     // antes del primer cobro es la comprobación de disponibilidad
                    return;
                }
                decir(MENSAJES[evento.detail] || MENSAJES.generico);
            });
            contenedor.appendChild(boton);
        }

        async function alPulsar(boton) {
            if (boton !== estado.boton || estado.enMarcha || estado.enviado) {
                return;
            }
            estado.enMarcha = true;
            decir('');
            try {
                if (!confirma.checked) {
                    decir(MENSAJES.confirma);
                    return crearBoton();
                }
                const celular = celularDeYappy(campo.value);
                if (!celular) {
                    decir(MENSAJES.celular);
                    return crearBoton();
                }
                const abierto = await enviar(raiz.dataset.nuevo, {metodo: 'yappy'});
                const datos = abierto.datos || {};
                if (!(abierto.ok && datos.codigo)) {
                    decir(datos.error || MENSAJES.generico);
                    if (datos.url) {
                        window.location.assign(datos.url);    // ya había un cobro abierto: seguir con ese
                        return;
                    }
                    return crearBoton();
                }
                const iniciado = await enviar(datos.url + '/yappy/iniciar', {celular: celular});
                const yappy = iniciado.datos || {};
                if (!(iniciado.ok && yappy.ok)) {
                    decir(yappy.mensaje || MENSAJES.generico);
                    return crearBoton();
                }
                if (boton !== estado.boton || typeof boton.eventPayment !== 'function') {
                    decir(MENSAJES.generico);
                    return crearBoton();
                }
                estado.enviado = true;
                boton.eventPayment({
                    transactionId: yappy.transactionId, documentName: yappy.documentName, token: yappy.token,
                });
                decir(MENSAJES.esperando);
                const resultado = document.getElementById('o_cobro_resultado');
                resultado.hidden = false;
                resultado.className = 'cobro-resultado espera';
                resultado.innerHTML = '<h2 id="o_cobro_titulo">Esperando el pago…</h2><p id="o_cobro_detalle"></p>' +
                    '<p class="cobro-quedan" id="o_cobro_quedan"></p>';
                pintar({tono: 'espera', estado: 'esperando', titulo: 'Esperando el pago…', detalle: MENSAJES.esperando});
                cuentaAtras(300);
                vigilar(datos.url + '/estado', () => window.location.replace(datos.url));
            } catch (error) {
                decir(MENSAJES.generico);
                crearBoton();
            } finally {
                estado.enMarcha = false;
            }
        }

        cargarScriptDeYappy(raiz.dataset.script).then((salio) => {
            if (!salio) {
                decir(MENSAJES.sinScript);
                return;
            }
            crearBoton();
        });
    }

    if (modo === 'estado') {
        pantallaDeEstado();
    } else if (modo === 'tarjeta') {
        pantallaDeTarjeta();
    } else if (modo === 'yappy') {
        pantallaDeYappy();
    }
})();
