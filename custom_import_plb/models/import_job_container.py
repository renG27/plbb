from odoo import models, fields, api

class ImportJobContainer(models.Model):
    _name = 'import.job.container'
    _description = 'Data Kontainer Job'
    _rec_name = 'display_name'
    # Inherit Mixin & Urutkan berdasarkan Sequence
    _inherit = ['import.sequence.mixin']
    _order = 'sequence, id'

    job_id = fields.Many2one('import.job', required=True, ondelete='cascade')
    



    # --- DATA UTAMA ---
    container_no = fields.Char('Nomor Kontainer', required=True, 
                               help="Format standar: 4 Huruf + 7 Angka")
    
    seal_no = fields.Char('Nomor Segel (Seal)', help="Wajib diisi untuk pelaporan BC")
    
    # --- SPESIFIKASI (SAMA DENGAN LS) ---
    # 1. Ukuran: 20ft, 40ft (Category: container)
    size_id = fields.Many2one('import.reference', string='Ukuran', 
                              domain=[('category','=','container')], required=True) 
    
    # 2. Tipe Muatan: FCL, LCL (Category: container_type)
    type_id = fields.Many2one('import.reference', string='Tipe (FCL/LCL)', 
                              domain=[('category','=','container_type')])

    # 3. Jenis Fisik: General, Reefer, Open Top (Category: container_kind)
    kind_id = fields.Many2one('import.reference', string='Jenis Fisik', 
                              domain=[('category','=','container_kind')])
    
    # --- LOGISTIK ---
    stuffing_date = fields.Date('Tgl Stuffing')
    
    date_gate_out = fields.Datetime('Tgl Gate Out (Port)', readonly=True, 
                                    help="Waktu truk keluar dari Pelabuhan/PLB")
                                    
    date_gate_in_dest = fields.Datetime('Tgl Gate In (Gudang)', readonly=True, 
                                        help="Waktu truk sampai di Gudang Tujuan")
                                        
    date_stripping = fields.Datetime('Tgl Bongkar', readonly=True, 
                                     help="Waktu kontainer dibongkar")

    # Helper untuk domain search di view
    job_state = fields.Selection(related='job_id.state', store=True, string='Status Job')

    # Field Display Name Cantik
    display_name = fields.Char(compute='_compute_display_name', store=True)

    @api.depends('container_no', 'size_id', 'type_id')
    def _compute_display_name(self):
        for rec in self:
            # Output: TCLU123456 (40 Feet - FCL)
            details = []
            if rec.size_id: details.append(rec.size_id.name)
            if rec.type_id: details.append(rec.type_id.name)
            
            detail_str = f" ({' - '.join(details)})" if details else ""
            rec.display_name = f"{rec.container_no}{detail_str}" if rec.container_no else "New Container"

    # --- LOGIC UX ---
    @api.onchange('container_no')
    def _onchange_container_no(self):
        """ Otomatis Huruf Besar saat ketik nomor kontainer """
        if self.container_no:
            self.container_no = self.container_no.upper().strip()