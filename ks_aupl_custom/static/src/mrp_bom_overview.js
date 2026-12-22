/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { BomOverviewDisplayFilter } from "@mrp/components/bom_overview_display_filter/mrp_bom_overview_display_filter";
import { useService } from "@web/core/utils/hooks";
import { onWillStart } from "@odoo/owl";
import { BomOverviewTable } from "@mrp/components/bom_overview_table/mrp_bom_overview_table";

patch(BomOverviewDisplayFilter.prototype, {
    setup() {
        super.setup();
        this.user = useService('user')
        this.hideCost = false;

        onWillStart(async () => {
            const group = await this.user.hasGroup("ks_aupl_custom.group_mis");
            this.hideCost = !group
            if (this.hideCost){
                if(this.displayOptions['costs']){
                    delete this.displayOptions['costs']
                }
                if(this.displayOptions['leadTimes']){
                    delete this.displayOptions['leadTimes']
                }
            }
        });

    },
});

patch(BomOverviewTable.prototype, {
    //---- Getters ----
    setup() {
        super.setup();
        this.user = useService('user')
        this.isMisGroup = false;

        onWillStart(async () => {
            this.isMisGroup = await this.user.hasGroup("ks_aupl_custom.group_mis");
            if(!this.isMisGroup){
                this.props.showOptions.costs = false
                this.props.showOptions.leadTimes = false
            }
        });

    },

    get showCosts() {
        if (!this.isMisGroup){
            return false
        }
        return this.props.showOptions.costs;;
    },
    get showLeadTimes() {
        if (!this.isMisGroup){
            return false
        }
        return this.props.showOptions.leadTimes;
    }
});