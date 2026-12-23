// El identificador de WhatsApp de un cliente que no muestra su teléfono (BSUID, «business-scoped user id» de Meta).
//
// Quien activa un nombre de usuario en WhatsApp puede esconder su número: el aviso de Meta llega entonces SIN `from`, `wa_id` ni
// `recipient_id`, y solo con `from_user_id` / `user_id` / `recipient_user_id`. Es el país, un punto y hasta 128 letras o cifras
// («PA.13491208655302741918»; el de una cuenta con portafolio padre lleva «ENT.» tras el país). NO es un teléfono: sus cifras no
// son de nadie. Para escribirle, la Graph API lo pide en `recipient`, sin `to` (si van los dos, gana `to`).

export const RE_BSUID = /^[A-Z]{2}\.(?:ENT\.)?[A-Za-z0-9]{1,128}$/;

export function esBsuid(id: string): boolean {
  return RE_BSUID.test(id);
}

/** El destinatario de un envío, en el campo que Meta pide: el teléfono en `to`, el identificador en `recipient`. */
export function destinatario(para: string): { to: string } | { recipient: string } {
  return esBsuid(para) ? { recipient: para } : { to: para };
}

/** Quién es el cliente de un aviso: su teléfono si Meta lo manda; si no, su identificador. Un valor mal formado no cuenta. */
export function clienteDelAviso(telefono: unknown, identificador: unknown): string | undefined {
  if (typeof telefono === "string" && telefono) return telefono;
  return typeof identificador === "string" && esBsuid(identificador) ? identificador : undefined;
}
