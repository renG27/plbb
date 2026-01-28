from odoo import models, fields, api, _

class ImportFinance(models.Model):
    _name = 'import.finance'
    _description = 'Dokumen Pengajuan Billing'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'billing_code'

    # === HEADER UTAMA ===
    name = fields.Char('No Referensi', required=True, copy=False, readonly=True, default='New')
    
    # Snapshot dari Job
    job_id = fields.Many2one('import.job', string='Job Referensi', required=True, readonly=True)
    
    # Info Job (Akan terisi otomatis dari Bawah)
    aju_number = fields.Char(string='Nomor Aju (26 Digit)', readonly=True)
    
    # [UPDATED] Field Nopen bisa terisi otomatis dari Tab Dokumen
    nopen = fields.Char(string='Nopen', help="Terisi otomatis jika upload dokumen Nopen")
    nopen_date = fields.Date(string='Tanggal Nopen', help="Terisi otomatis jika upload dokumen Nopen")
    
    # === ENTITAS ===
    importir_id = fields.Many2one('import.partner', string='Importir', readonly=True)
    customer_id = fields.Many2one('import.partner', string='Customer', readonly=True)

    # === COMMERCIAL INVOICE ===
    commercial_invoice_number = fields.Char('Invoice No', readonly=True)
    commercial_invoice_date = fields.Date('Invoice Date', readonly=True)

    # === DATA KEMASAN ===
    total_kemasan = fields.Integer('Jumlah Kemasan', readonly=True)
    kemasan_uom = fields.Char('Satuan Kemasan', readonly=True)
    container_summary = fields.Char('Jumlah Kontainer', readonly=True)

    # === STATUS BILLING ===
    billing_type = fields.Selection([
        ('impor', 'Bea Masuk & Pajak Impor'),
        ('cust', 'Biaya Operasional'),
        ('other', 'Lainnya')
    ], string='Type Transaksi', default='impor', required=True, tracking=True)
    
    # [UPDATED] Field Billing bisa terisi otomatis dari Tab Dokumen
    billing_code = fields.Char('Kode Billing (Simponi)', tracking=True, help="Terisi otomatis jika upload dokumen Billing")
    due_date = fields.Date('Tgl JTT Billing', tracking=True, help="Terisi otomatis jika upload dokumen Billing")
    
    ntpn = fields.Char('Kode NTPN', tracking=True)
    payment_date = fields.Date('Tgl BPN (Bayar)', tracking=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirm', 'Menunggu Bayar'),
        ('paid', 'Lunas'),
        ('cancel', 'Batal')
    ], string='Status', default='draft', tracking=True)

    # === PEMBAYARAN ===
    nilai_bm = fields.Float('Bea Masuk', tracking=True)
    nilai_bmt = fields.Float('BMT', tracking=True)
    nilai_cukai = fields.Float('Cukai', tracking=True)
    nilai_ppn = fields.Float('PPN', tracking=True)
    nilai_ppnbm = fields.Float('PPnBM', tracking=True)
    nilai_pph = fields.Float('PPh', tracking=True)
    nilai_denda = fields.Float('Denda', tracking=True)
    
    total_tagihan = fields.Float('TOTAL PEMBAYARAN', compute='_compute_total', store=True)

    # === TABS ===
    payment_proof_ids = fields.One2many('import.finance.proof', 'finance_id', string='Bukti Pembayaran')
    document_ids = fields.One2many('import.finance.document', 'finance_id', string='Dokumen Pelengkap')

    @api.model
    def create(self, vals):
        if vals.get('name', 'New') == 'New':
            vals['name'] = self.env['ir.sequence'].next_by_code('import.finance') or 'New'
        return super(ImportFinance, self).create(vals)

    @api.depends('nilai_bm', 'nilai_bmt', 'nilai_cukai', 'nilai_ppn', 'nilai_ppnbm', 'nilai_pph', 'nilai_denda')
    def _compute_total(self):
        for rec in self:
            rec.total_tagihan = (
                rec.nilai_bm + rec.nilai_bmt + rec.nilai_cukai + 
                rec.nilai_ppn + rec.nilai_ppnbm + rec.nilai_pph + rec.nilai_denda
            )

    def action_confirm(self):
        self.write({'state': 'confirm'})

    def action_paid(self):
        self.write({'state': 'paid'})
        # Sync Balik ke Job (Billing, NTPN, Nopen juga ikut ke-sync jika ada)
        if self.billing_type == 'impor' and self.job_id:
            vals_to_update = {
                'state': 'paid',
                'billing_code': self.billing_code,
                'ntpn': self.ntpn,
                'tax_payment_date': self.payment_date,
            }
            # Jika Nopen di Finance terisi, update juga ke Job (biar sinkron)
            if self.nopen:
                vals_to_update['nopen'] = self.nopen
            if self.nopen_date:
                vals_to_update['nopen_date'] = self.nopen_date
                
            self.job_id.write(vals_to_update)
            self.job_id.message_post(body=f"Pembayaran Pajak Selesai via Finance {self.name}. NTPN: {self.ntpn}")

    def action_cancel(self):
        self.write({'state': 'cancel'})
    
    def action_draft(self):
        self.write({'state': 'draft'})

    def _update_parent_header(self):
        """ 
        Mendeteksi jenis dokumen dan mengupdate Header Finance SERTA Header Job secara Real-time.
        """
        for rec in self:
            if rec.type_id and rec.finance_id:
                doc_name = rec.type_id.name.lower()
                job = rec.finance_id.job_id  # Ambil Job terkait
                
                # --- LOGIC 1: DOKUMEN BILLING ---
                if 'billing' in doc_name:
                    # 1. Update Header Finance
                    rec.finance_id.write({
                        'billing_code': rec.doc_no,
                        'due_date': rec.doc_date
                    })
                    
                    # 2. Update Header Job (Real-time Sync)
                    if job:
                        job.write({
                            'billing_code': rec.doc_no,
                            # Job tidak punya field due_date billing, jadi cukup kodenya saja
                        })
                
                # --- LOGIC 2: DOKUMEN NOPEN / PENDAFTARAN ---
                # Mencakup kata 'nopen', 'pendaftaran', 'sptnp', 'tanda terima', 'respon'
                if any(x in doc_name for x in ['nopen', 'pendaftaran', 'sptnp', 'tanda terima', 'respon']):
                    # 1. Update Header Finance
                    rec.finance_id.write({
                        'nopen': rec.doc_no,
                        'nopen_date': rec.doc_date
                    })
                    
                    # 2. Update Header Job (Real-time Sync)
                    if job:
                        job.write({
                            'nopen': rec.doc_no,
                            'nopen_date': rec.doc_date
                        })


class ImportFinanceProof(models.Model):
    _name = 'import.finance.proof'
    _description = 'Bukti Pembayaran Finance'
    
    finance_id = fields.Many2one('import.finance', string='Billing Ref', ondelete='cascade')
    bank_name = fields.Char('Bank Pengirim', required=True)
    method = fields.Selection([('transfer', 'Transfer'), ('cek', 'Cek/Giro'), ('cash', 'Tunai')], default='transfer')
    date = fields.Date('Tanggal Transfer', default=fields.Date.today)
    amount = fields.Float('Nominal Bayar', required=True)
    file_proof = fields.Binary('Upload Struk/Bukti')
    file_name = fields.Char('Nama File')
    note = fields.Char('Catatan')


class ImportFinanceDocument(models.Model):
    _name = 'import.finance.document'
    _description = 'Dokumen Pelengkap Billing'
    
    finance_id = fields.Many2one('import.finance', string='Billing Ref', ondelete='cascade')
    type_id = fields.Many2one('import.reference', string='Jenis Dokumen', domain=[('category', '=', 'doc_type')])
    doc_no = fields.Char('Nomor Dokumen')
    doc_date = fields.Date('Tanggal Dokumen')
    file_upload = fields.Binary('File Dokumen')
    file_name = fields.Char('Nama File')
    note = fields.Text('Keterangan')

    # === LOGIC UPDATE HEADER OTOMATIS (BAWAH KE ATAS) ===
    
    @api.model
    def create(self, vals):
        res = super(ImportFinanceDocument, self).create(vals)
        res._update_parent_header()
        return res

    def write(self, vals):
        res = super(ImportFinanceDocument, self).write(vals)
        if any(f in vals for f in ['type_id', 'doc_no', 'doc_date']):
            for rec in self:
                rec._update_parent_header()
        return res

    def _update_parent_header(self):
        """ 
        Mendeteksi jenis dokumen dan mengupdate Header Finance:
        1. 'Billing' -> Update Kode Billing & Jatuh Tempo
        2. 'Nopen' / 'Pendaftaran' -> Update Nopen & Tanggal Nopen
        """
        for rec in self:
            if rec.type_id and rec.finance_id:
                doc_name = rec.type_id.name.lower()
                
                # Logic 1: Billing
                if 'billing' in doc_name:
                    rec.finance_id.write({
                        'billing_code': rec.doc_no,
                        'due_date': rec.doc_date
                    })
                
                # Logic 2: Nopen (NEW)
                # Mencakup kata 'nopen', 'pendaftaran', 'sptnp', atau 'respon'
                if any(x in doc_name for x in ['nopen', 'pendaftaran', 'sptnp', 'tanda terima']):
                    rec.finance_id.write({
                        'nopen': rec.doc_no,
                        'nopen_date': rec.doc_date
                    })