/** @odoo-module **/

import { KsDateFilter } from "@ks_dashboard_ninja/components/date_filter/date_filter";
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";

patch(KsDateFilter.prototype, {
    setup() {
        super.setup(...arguments);
        Object.assign(this.ks_date_filter_selections || {}, {
            't_fiscal_year': _t('This Financial Year'),
            'n_fiscal_year': _t('Next Financial Year'),
            'ls_fiscal_year': _t('Last Financial Year'),
        });
    },
});
