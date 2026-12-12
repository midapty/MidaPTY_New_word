/** @odoo-module **/
// La pantalla «Pedido»: la insignia del estado simple, las tarjetas de pago / factura / entrega y la línea de tiempo.
// Todo es de SOLO LECTURA: el servidor (sale.order._dcasa_resumen y _dcasa_linea_tiempo) ya entrega el texto listo y
// solo con lo que la persona puede ver; aquí solo se dibuja. Las clases de color son dcasa_ped_tono_<tono>.
import { Component, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

// El estado simple -> el tono de la insignia: el mismo cuadro que motor/estado.py::TONO_ESTADO (una prueba cuida que no se
// desparejen). Los tonos son los del panel (dcasa_interfaz, scss/insignias.scss): la insignia usa su misma clase.
export const TONO_ESTADO = {
    por_pagar: "aviso",
    abono: "aviso",
    pagado: "exito",
    por_enviar: "aviso",
    en_camino: "info",
    parcial: "info",
    entregado: "exito",
    devuelto: "critico",
    reembolsado: "critico",
    cancelado: "critico",
};

// Los tonos que conoce el panel; «nota» (lo que escribe una persona) se pinta como neutro.
const TONOS_DEL_PANEL = ["exito", "aviso", "critico", "info", "neutro"];

/** Las clases de una insignia de estado, con el tono del panel (`o_dcasa_insignia o_tono_*`). */
export function claseInsignia(tono) {
    return `dcasa_ped_insignia o_dcasa_insignia o_tono_${TONOS_DEL_PANEL.includes(tono) ? tono : "neutro"}`;
}

export class EstadoInsignia extends Component {
    static template = "dcasa_pedidos.EstadoInsignia";
    static props = { ...standardFieldProps };

    get clave() {
        return this.props.record.data[this.props.name] || "";
    }

    get texto() {
        const seleccion = this.props.record.fields[this.props.name].selection || [];
        const par = seleccion.find(([valor]) => valor === this.clave);
        return par ? par[1] : "";
    }

    get clase() {
        return claseInsignia(TONO_ESTADO[this.clave]);
    }
}

registry.category("fields").add("dcasa_estado_insignia", {
    component: EstadoInsignia,
    displayName: "Estado del pedido (insignia)",
    supportedTypes: ["selection"],
});

const TARJETAS = [
    { clave: "pago", titulo: "Pago", icono: "fa-money" },
    { clave: "factura", titulo: "Factura", icono: "fa-file-text-o" },
    { clave: "entrega", titulo: "Entrega", icono: "fa-cube" },
];

export class PedidoResumen extends Component {
    static template = "dcasa_pedidos.PedidoResumen";
    static props = { ...standardFieldProps };

    setup() {
        this.action = useService("action");
    }

    get tarjetas() {
        const datos = this.props.record.data[this.props.name];
        if (!datos) {
            return [];
        }
        return TARJETAS.filter((t) => datos[t.clave]).map((t) => ({
            ...t,
            datos: datos[t.clave],
            claseInsignia: claseInsignia(datos[t.clave].tono),
        }));
    }

    abrir(documento) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: documento.modelo,
            res_id: documento.id,
            views: [[false, "form"]],
            target: "current",
        });
    }
}

registry.category("fields").add("dcasa_pedido_resumen", {
    component: PedidoResumen,
    displayName: "Pago, factura y entrega",
    supportedTypes: ["json"],
});

const A_LA_VISTA = 8;

export class LineaTiempo extends Component {
    static template = "dcasa_pedidos.LineaTiempo";
    static props = { ...standardFieldProps };

    setup() {
        this.action = useService("action");
        this.state = useState({ todo: false });
    }

    get eventos() {
        return this.props.record.data[this.props.name] || [];
    }

    get visibles() {
        return this.state.todo ? this.eventos : this.eventos.slice(0, A_LA_VISTA);
    }

    get faltan() {
        return Math.max(this.eventos.length - A_LA_VISTA, 0);
    }

    // Los eventos del mismo día van juntos bajo su encabezado («Hoy», «Ayer», «sáb 12 dic 2026»).
    get dias() {
        const grupos = [];
        for (const evento of this.visibles) {
            const ultimo = grupos[grupos.length - 1];
            if (ultimo && ultimo.dia === evento.dia) {
                ultimo.eventos.push(evento);
            } else {
                grupos.push({ dia: evento.dia, eventos: [evento] });
            }
        }
        return grupos;
    }

    abrir(documento) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: documento.modelo,
            res_id: documento.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    mostrarTodo() {
        this.state.todo = true;
    }
}

registry.category("fields").add("dcasa_linea_tiempo", {
    component: LineaTiempo,
    displayName: "Línea de tiempo del pedido",
    supportedTypes: ["json"],
});
