import { LightningElement, api, wire } from 'lwc';
import { getRecord, getFieldValue } from 'lightning/uiRecordApi';
import VISIT_WINDOW from '@salesforce/schema/MaintenancePlan.Visit_Window_Days__c';

export default class MaintenanceWindowBadge extends LightningElement {
    @api recordId;

    @wire(getRecord, { recordId: '$recordId', fields: [VISIT_WINDOW] })
    plan;

    get days() {
        return getFieldValue(this.plan.data, VISIT_WINDOW);
    }
}
