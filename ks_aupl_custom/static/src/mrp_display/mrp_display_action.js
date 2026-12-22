/** @odoo-module */

import { patch } from "@web/core/utils/patch";
import { MrpDisplayAction } from "@mrp_workorder/mrp_display/mrp_display_action";

patch(MrpDisplayAction.prototype, {
    get fieldsStructure() {
        let res = super.fieldsStructure;
        res['mrp.workorder'].push("remarks",  "scrap_product_id", "scrap_quantity","check_sheet","mo_target_qty","mo_service_color");
        res['mrp.production'].push("target_qty", "service_color")
        return res;
    }
})