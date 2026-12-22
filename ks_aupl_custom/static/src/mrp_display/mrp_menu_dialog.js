/** @odoo-module **/

import {MrpMenuDialog} from "@mrp_workorder/mrp_display/dialog/mrp_menu_dialog";
import {patch} from "@web/core/utils/patch";
import {Dialog} from "@web/core/dialog/dialog";
import {useState} from "@odoo/owl";
import { RemarksPopup } from '@ks_aupl_custom/mrp_display/remark_dialog';

patch(MrpMenuDialog.prototype, {

    setup() {
        super.setup();
        this.dialog = this.env.services.dialog;
        this.orm = this.env.services.orm;
    },

    openRemarksPopup() {
        this.dialogService.add(RemarksPopup, {
            confirm: this.saveRemarks.bind(this),
            close: () => this.dialog.remove(),
            remark: this.props.record.data.remarks,
        });
    },

    async saveRemarks(remarks) {
        await this.orm.call(
            'mrp.workorder',
            'update_remarks',
            [this.props.record.resId],
            {remarks: remarks}
        );
        this.props.record.data.remarks = remarks
    },
});


