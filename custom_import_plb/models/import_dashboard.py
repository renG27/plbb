from odoo import models, fields, api

class ImportDashboard(models.Model):
    _name = 'import.dashboard'
    _description = 'Dashboard Overview Import'

    name = fields.Char('Nama Divisi')
    type = fields.Selection([
        ('marketing', 'Marketing (Job Orders)'),
        ('customs', 'Import (PPJK)'),
        ('finance', 'Finance & Billing'),
        ('logistics', 'Logistik (Gudang)'),
        # [NEW] Tipe Baru
        ('overview', 'Management Overview') 
    ], string='Tipe', required=True)
    
    color = fields.Integer('Warna Kartu')

    # Field Statistik
    count_main = fields.Integer('Angka Utama', compute='_compute_counts')
    label_main = fields.Char('Label Utama', compute='_compute_counts')
    
    count_secondary = fields.Integer('Angka Sekunder', compute='_compute_counts')
    label_secondary = fields.Char('Label Sekunder', compute='_compute_counts')
    
    count_alert = fields.Integer('Angka Alert', compute='_compute_counts')
    label_alert = fields.Char('Label Alert', compute='_compute_counts')

    def _compute_counts(self):
        for rec in self:
            # Reset Default
            rec.count_main = 0
            rec.label_main = ""
            rec.count_secondary = 0
            rec.label_secondary = ""
            rec.count_alert = 0
            rec.label_alert = ""

            # =========================================================
            # 1. MARKETING (Draft & Cancel)
            # =========================================================
            if rec.type == 'marketing':
                rec.count_main = self.env['import.job'].search_count([('state', '=', 'draft')])
                rec.label_main = "Draft Jobs"
                
                rec.count_secondary = self.env['import.job'].search_count([('state', '=', 'cancel')])
                rec.label_secondary = "Cancelled"

            # =========================================================
            # 2. CUSTOMS (Progress & Error)
            # =========================================================
            elif rec.type == 'customs':
                rec.count_main = self.env['import.job'].search_count([('state', 'in', ['ready', 'sent', 'billing'])])
                rec.label_main = "On Progress"
                
                # Logic Error Unik (Per Job)
                error_logs = self.env['import.job.log'].search([('status', 'in', ['failed', 'reject'])])
                unique_ids = list(set(error_logs.mapped('job_id.id')))
                rec.count_alert = self.env['import.job'].search_count([('id', 'in', unique_ids), ('state', '!=', 'done')])
                rec.label_alert = "Job Reject/Error"

            # =========================================================
            # 3. FINANCE (Unpaid & Paid)
            # =========================================================
            elif rec.type == 'finance':
                rec.count_main = self.env['import.finance'].search_count([('state', '=', 'unpaid')])
                rec.label_main = "Tagihan Pending"
                
                rec.count_secondary = self.env['import.finance'].search_count([('state', '=', 'paid')])
                rec.label_secondary = "Lunas (Paid)"

            # =========================================================
            # 4. LOGISTIK (SPPB & Done)
            # =========================================================
            elif rec.type == 'logistics':
                rec.count_main = self.env['import.job'].search_count([('state', '=', 'sppb')])
                rec.label_main = "Siap Keluar (SPPB)"
                
                rec.count_secondary = self.env['import.job'].search_count([('state', '=', 'done')])
                rec.label_secondary = "Selesai (History)"

            # =========================================================
            # 5. [NEW] MANAGEMENT OVERVIEW (HELICOPTER VIEW)
            # =========================================================
            elif rec.type == 'overview':
                # MAIN: Total Job Aktif (Beban Kerja Real-time)
                # Bukan Done dan Bukan Cancel
                rec.count_main = self.env['import.job'].search_count([('state', 'not in', ['done', 'cancel'])])
                rec.label_main = "Total Active Jobs"

                # SECONDARY: Total Prestasi (Done)
                rec.count_secondary = self.env['import.job'].search_count([('state', '=', 'done')])
                rec.label_secondary = "Total Completed"

                # ALERT: Gabungan Masalah (Error Job + Tagihan Macet)
                # 1. Error Job
                err_logs = self.env['import.job.log'].search([('status', 'in', ['failed', 'reject'])])
                err_ids = list(set(err_logs.mapped('job_id.id')))
                count_job_err = self.env['import.job'].search_count([('id', 'in', err_ids), ('state', '!=', 'done')])
                # 2. Unpaid
                count_bill_err = self.env['import.finance'].search_count([('state', '=', 'unpaid')])
                
                rec.count_alert = count_job_err + count_bill_err
                rec.label_alert = "Critical Issues"

    # --- ACTION BUTTONS ---

    def action_open_view(self):
        """ Klik Kotak Utama / Judul """
        self.ensure_one()
        # Default Action (Job Order)
        action = self.env.ref('custom_import_plb.action_import_job').read()[0]
        
        if self.type == 'marketing':
            action['domain'] = [('state', '=', 'draft')]
            action['name'] = 'Draft Jobs'
            
        elif self.type == 'customs':
            action['domain'] = [('state', 'in', ['ready', 'sent', 'billing'])]
            action['name'] = 'On Progress (Ke Pabean)'
            
        elif self.type == 'finance':
            # Arahkan ke Finance
            action = self.env.ref('custom_import_plb.action_import_finance').read()[0]
            action['domain'] = [('state', '=', 'unpaid')]
            action['name'] = 'Tagihan Pending'
            
        elif self.type == 'logistics':
            action['domain'] = [('state', '=', 'sppb')]
            action['name'] = 'Siap Gate Out (SPPB)'
            
        elif self.type == 'overview':
            # HELICOPTER VIEW: Buka Semua, Group By Status
            action['domain'] = [] # Kosong = Semua
            action['name'] = 'All Jobs Overview'
            action['context'] = {'group_by': 'state'} # Biar tampil kayak papan Kanban
            
        return action

    def action_open_secondary(self):
        """ Klik Link Kecil (Kanan Bawah) """
        self.ensure_one()
        action = self.env.ref('custom_import_plb.action_import_job').read()[0]
        
        if self.type == 'marketing':
            action['domain'] = [('state', '=', 'cancel')]
            action['name'] = 'Cancelled Jobs'
        elif self.type == 'finance':
            action = self.env.ref('custom_import_plb.action_import_finance').read()[0]
            action['domain'] = [('state', '=', 'paid')]
            action['name'] = 'History Pembayaran'
        elif self.type == 'logistics':
            action['domain'] = [('state', '=', 'done')]
            action['name'] = 'Arsip Job Selesai'
        elif self.type == 'overview':
            action['domain'] = [('state', '=', 'done')]
            action['name'] = 'All Completed Jobs'
            
        return action

    def action_open_alert(self):
        """ Klik Tulisan Error Merah """
        self.ensure_one()
        
        # Prioritaskan membuka Job yang Error dulu
        if self.type in ['customs', 'overview']:
            err_logs = self.env['import.job.log'].search([('status', 'in', ['failed', 'reject'])])
            job_ids = list(set(err_logs.mapped('job_id.id')))
            
            return {
                'name': 'Critical / Rejected Jobs',
                'type': 'ir.actions.act_window',
                'res_model': 'import.job',
                'view_mode': 'tree,form',
                'domain': [('id', 'in', job_ids), ('state', '!=', 'done')],
            }