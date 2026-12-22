/** @odoo-module */

import {Dialog} from "@web/core/dialog/dialog";
import {Component, useState} from "@odoo/owl";

export class RemarksPopup extends Component {
    setup() {
        this.state = useState({remarks: this.getRemark});
    }

    onSave() {
        if (this.props.confirm) {
            this.props.confirm(this.state.remarks);
        }
        this.props.close();
    }
    get getRemark(){
        return this.props.remark
    }
}

RemarksPopup.template = "ks_aupl_custom.RemarksPopup";
RemarksPopup.props = {
    close: Function,
    confirm: {type: Function, optional: true},
    remark: String,
}
RemarksPopup.components = {Dialog};
