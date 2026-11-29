import { patch } from '@web/core/utils/patch';

import { PaymentForm } from '@payment/interactions/payment_form';

patch(PaymentForm.prototype, {

    /**
     * El pago contra entrega no se paga ahora: el botón dice «Confirmar pedido», como «Pago en la tienda».
     *
     * @override
     */
    _isPayLaterPaymentMethod(paymentMethodCode) {
        return paymentMethodCode === 'contra_entrega' || super._isPayLaterPaymentMethod(...arguments);
    }

});
