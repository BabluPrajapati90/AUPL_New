/** @odoo-module **/

import {MrpDisplayRecord} from "@mrp_workorder/mrp_display/mrp_display_record";
import {patch} from "@web/core/utils/patch";
import {useService} from "@web/core/utils/hooks";
import { useRef } from "@odoo/owl";



patch(MrpDisplayRecord.prototype, {
    setup() {
        super.setup();
        this.actionService = useService("action");
        this.inputRemarkRef = useRef("remark_input");
        this.inputCheckSheetRef = useRef("check_sheet_input");
    },

    async onChangeRemarkDescription(ev) {
        ev.preventDefault()
        if (!ev.target.value || !ev.target.value.trim()) {
            // Show validation error notification
            this.env.services.notification.add(
                'Please enter remarks before proceeding.',
                {
                    type: 'danger',    // or 'warning' depending on your UI style
                    sticky: false,
                    title: 'Validation Error'
                }
            );
            return;
        }
        if (this.props.record.resModel === 'mrp.workorder') {
            await this.env.model.orm.call(
                'mrp.workorder',
                'update_remarks',
                [this.props.record.resId],
                {remarks: ev.target.value}
            );
            this.props.record.data.remarks = ev.target.value
        }
    },
    async onChangeCheckSheetDescription(ev) {
        ev.preventDefault()
        if (!ev.target.value || !ev.target.value.trim()) {
            // Show validation error notification
            this.env.services.notification.add(
                'Please enter check before proceeding.',
                {
                    type: 'danger',    // or 'warning' depending on your UI style
                    sticky: false,
                    title: 'Validation Error'
                }
            );
            return;
        }
        if (this.props.record.resModel === 'mrp.workorder') {
            await this.env.model.orm.call(
                'mrp.workorder',
                'update_check_sheet',
                [this.props.record.resId],
                {check_sheet: ev.target.value}
            );
            this.props.record.data.check_sheet = ev.target.value
        }
    },

    onClickValidateButton() {
        if (!this.inputRemarkRef.el.value || !this.inputCheckSheetRef.el.value ) {
            this.env.services.notification.add(
                'Please enter remarks and check sheet ref. before proceeding.',
                {
                    type: 'danger',    // or 'warning' depending on your UI style
                    sticky: false,
                    title: 'Validation Error'
                }
            );
            return;
        }
        if (this.state.underValidation) { // Already under validation: cancel the validation process
            this.props.removeFromValidationStack(this.props.record, false);
            this.state.underValidation = false;
        } else {
            // Start the record's validation process (delayed actual validation).
            this.validate();
        }
    },

    get targetQty() {
        if (this.props.record.resModel === 'mrp.workorder') {
            return this.record.mo_target_qty
        }
        if (this.props.record.resModel === 'mrp.production') {
            return this.record.target_qty
        }
        return null;
    },
    get serviceColor() {
        if (this.props.record.resModel === 'mrp.workorder') {
            const service_color_arr = this.record.mo_service_color
            return  service_color_arr ? service_color_arr[1] :'None'
        }
        if (this.props.record.resModel === 'mrp.production') {
            const service_color_arr = this.record.mo_service_color
            return  service_color_arr ? service_color_arr[1] :'None'
        }
        return null;
    },
    get remarksDescription() {
        if (this.props.record.resModel === 'mrp.workorder') {
            return this.record.remarks
        }
        return null;
    },
    get checkSheetDescription() {
        if (this.props.record.resModel === 'mrp.workorder') {
            return this.record.check_sheet
        }
        return null;
    },
    get scrapProductName() {
        if (this.props.record.resModel === 'mrp.workorder') {
            return this.record.scrap_product_id[1]
        }
        return null;
    },
    get scrapProductQuantity() {
        if (this.props.record.resModel === 'mrp.workorder') {
            return this.record.scrap_quantity
        }
        return null;
    },
    get lotNumberDetails() {
        if (this.props.production.data.lot_producing_id) {
            return this.props.production.data.lot_producing_id[1]
        }
        return null;
    },
    async openLotRecord(ev) {
        const lot_producing_id = this.props.production.data.lot_producing_id[0]
        return this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: "stock.lot",
            res_id: lot_producing_id,
            views: [[false, "form"]],
            target: "new",
        });
    }
})
