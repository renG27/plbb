import math # [NEW] Wajib untuk fungsi ceil dan floor
from odoo import models, fields, api

class ImportJobLine(models.Model):
    _name = 'import.job.line'
    _description = 'Detail Barang Job Order'
    # Inherit Mixin & Urutkan berdasarkan Sequence
    _inherit = ['import.sequence.mixin']
    _order = 'sequence, id'
    job_id = fields.Many2one('import.job', required=True, ondelete='cascade')
    
    # --- DATA BARANG (Snapshot - No Related) ---
    # Kita putus relasi 'related' agar perubahan di Job tidak merusak Master Data
    product_id = fields.Many2one('import.product', string='Uraian Barang', required=True)
    product_display_name = fields.Char(
        related='product_id.display_name', 
        string='Nama Produk (Display)', 
        readonly=True
    )
    hs_code = fields.Char(string='HS Code', store=True)
    description = fields.Text(string='Uraian Barang', store=True)
    brand = fields.Char(string='Merk/Brand', store=True)
    
    # --- SPESIFIKASI TAMBAHAN (Sesuai LS) ---
    condition = fields.Selection([
        ('baru', 'Baru'),
        ('bukan_baru', 'Bukan Baru/Bekas')
    ], string='Kondisi Barang', required=True, default='baru')
    
    type_detail = fields.Char('Tipe / Model')
    size_detail = fields.Char('Ukuran / Dimensi')
    spec_other = fields.Char('Spesifikasi Lain')
    
    # --- LEGALITAS ASAL ---
    country_of_origin = fields.Many2one('import.reference', string='Negara Asal', 
                                        domain=[('category', '=', 'country_code')])

    # --- KUANTITAS GANDA (DUAL UOM) ---
    qty = fields.Float('Qty Fisik (Gudang)', required=True, 
                        help="Satuan Stok Utama (misal: Kg/Pcs)")
    uom_id = fields.Many2one('import.reference', string='Satuan Fisik', 
                             domain=[('category', '=', 'uom')], required=True)
    
    qty_invoice = fields.Float('Qty Invoice', help="Jumlah sesuai pembelian")
    uom_invoice_id = fields.Many2one('import.reference', string='Satuan Invoice', 
                                     domain=[('category', '=', 'uom')])

    # --- KONVERSI ---
    conversion_id = fields.Many2one('import.product.conversion', string='Rumus Konversi')

    # --- KEUANGAN (MIRRORING INVOICE/LS) ---
    price_unit = fields.Float('Harga Satuan')
    
    # [NEW] Field Penampung Uang per Baris
    freight_amount = fields.Float('Freight (Line)', digits=(12, 3))
    insurance_amount = fields.Float('Insurance (Line)', digits=(12, 3))
    
    # Total CIF = (Qty * Harga) + Freight + Insurance
    cif_amount = fields.Float('Total CIF', compute='_compute_cif', digits=(12, 3), store=True)
    price_subtotal = fields.Float('Subtotal (FOB)', compute='_compute_subtotal', store=True, digits=(12, 3))
    
    # =========================================================
    # [NEW] HITUNGAN PAJAK PER BARIS (STRICT MODE - JOB ORDER)
    # =========================================================
    
    # 1. Bea Masuk (BM) - Ceiling 1000
    tarif_bm = fields.Selection([
        ('0.0', '0%'), ('2.5', '2.5%'), ('5.0', '5%'), ('7.5', '7.5%'), 
        ('10.0', '10%'), ('12.5', '12.5%'), ('15.0', '15%'), ('17.5', '17.5%'), ('20.0', '20%')
    ], string='Tarif BM', required=True)
    nilai_bm = fields.Float('Nilai BM', compute='_compute_import_taxes_line', store=True)

    # 2. Bea Masuk Tambahan (BMT) - Ceiling 1000
    tarif_bmt = fields.Selection([
        ('0.0', '0%'), ('2.5', '2.5%'), ('5.0', '5%'), ('7.5', '7.5%'), 
        ('10.0', '10%'), ('12.5', '12.5%'), ('15.0', '15%'), ('17.5', '17.5%'), ('20.0', '20%')
    ], string='Tarif BMT', required=True)
    nilai_bmt = fields.Float('Nilai BMT', compute='_compute_import_taxes_line', store=True)

    # 3. PPN - Floor Satuan
    tarif_ppn = fields.Float('Tarif PPN (%)', required=True)
    nilai_ppn = fields.Float('Nilai PPN', compute='_compute_import_taxes_line', store=True)

    # 4. PPNBM - Floor Satuan
    tarif_ppnbm = fields.Float('Tarif PPNBM (%)', required=True)
    nilai_ppnbm = fields.Float('Nilai PPNBM', compute='_compute_import_taxes_line', store=True)

    # 5. PPh (Pasal 22) - Floor DPP 1000
    tarif_pph = fields.Selection([
        ('2.5', '2.5% (API)'), 
        ('7.5', '7.5% (Non-API)'), 
        ('15.0', '15% (Tanpa NPWP)'),
        ('0.5', '0.5% (Khusus)'),
        ('0.0', '0% (Bebas)')
    ], string='Tarif PPh', required=True)
    nilai_pph = fields.Float('Nilai PPh', compute='_compute_import_taxes_line', store=True)

    @api.depends('cif_amount', 'job_id.ndpbm', 'tarif_bm', 'tarif_bmt', 'tarif_ppn', 'tarif_ppnbm', 'tarif_pph')
    def _compute_import_taxes_line(self):
        """
        [STRICT MODE] Perhitungan Pajak Impor untuk Job Order (PIB).
        Wajib menggunakan pembulatan CEILING (Ke Atas) dan FLOOR (Ke Bawah) secara ketat.
        """
        for line in self:
            # 1. Nilai Pabean (CIF x NDPBM)
            ndpbm = line.job_id.ndpbm or 1.0
            nilai_pabean = line.cif_amount * ndpbm

            # Konversi tarif dari String ke Float
            f_tarif_bm = float(line.tarif_bm) if line.tarif_bm else 0.0
            f_tarif_bmt = float(line.tarif_bmt) if line.tarif_bmt else 0.0
            f_tarif_pph = float(line.tarif_pph) if line.tarif_pph else 0.0

            # 2. Hitung BM (Ceiling Ribuan)
            raw_bm = nilai_pabean * (f_tarif_bm / 100.0)
            line.nilai_bm = math.ceil(raw_bm / 1000.0) * 1000.0

            # 3. Hitung BMT (Ceiling Ribuan)
            raw_bmt = nilai_pabean * (f_tarif_bmt / 100.0)
            line.nilai_bmt = math.ceil(raw_bmt / 1000.0) * 1000.0

            # 4. Tentukan Nilai Impor (DPP)
            nilai_impor = nilai_pabean + line.nilai_bm + line.nilai_bmt

            # 5. Hitung PPN (Floor Satuan)
            raw_ppn = nilai_impor * (line.tarif_ppn / 100.0)
            line.nilai_ppn = math.floor(raw_ppn)

            # 6. Hitung PPNBM (Floor Satuan)
            raw_ppnbm = nilai_impor * (line.tarif_ppnbm / 100.0)
            line.nilai_ppnbm = math.floor(raw_ppnbm)

            # 7. Hitung PPh (Floor DPP Ribuan dulu, baru kali tarif)
            dpp_pph = math.floor(nilai_impor / 1000.0) * 1000.0
            line.nilai_pph = dpp_pph * (f_tarif_pph / 100.0)

    # --- FISIK (BERAT & VOLUME) ---
    netto = fields.Float('Netto (Kg)', required=True)
    bruto = fields.Float('Bruto (Kg)')
    volume = fields.Float('Volume/Pcs (m3)')
    total_volume = fields.Float('Total Vol (m3)', compute='_compute_volume', store=True)

    # --- KEMASAN ---
    packaging_id = fields.Many2one('import.reference', string='Jenis Kemasan', domain=[('category', '=', 'packaging')])
    packaging_qty = fields.Integer('Jml Kemasan')

    # --- TRACEABILITY ---
    origin_line_id = fields.Many2one('import.job.line', string='Asal Barang (BC 1.6)')
    
    # [FIX] Rename Field untuk konsistensi dengan mapping di LS
    # Dulu: ls_line_ref_id (Integer), Sekarang: ls_line_id (Many2one)
    # Kita pakai Many2one agar lebih mudah ditelusuri
    ls_line_id = fields.Many2one('import.request.ls.line', string='Link Baris LS', index=True)

    # --- LOGIC ---
    @api.depends('qty_invoice', 'price_unit')
    def _compute_subtotal(self):
        for rec in self:
            rec.price_subtotal = rec.qty_invoice * rec.price_unit

    @api.depends('price_subtotal', 'freight_amount', 'insurance_amount')
    def _compute_cif(self):
        for rec in self:
            # Rumus Bersih: FOB + Freight + Insurance
            rec.cif_amount = rec.price_subtotal + rec.freight_amount + rec.insurance_amount
            
    @api.depends('qty_invoice', 'volume')
    def _compute_volume(self):
        for rec in self:
            rec.total_volume = rec.qty_invoice * rec.volume

    @api.onchange('product_id')
    def _onchange_product(self):
        if self.product_id:
            # Default tarik satuan stok
            self.uom_id = self.product_id.uom_id
            self.price_unit = self.product_id.price_estim
            
            # [FIX] Auto-fill snapshot data (Karena bukan related lagi)
            self.hs_code = self.product_id.hs_code
            self.description = self.product_id.name
            self.brand = self.product_id.brand

    def action_open_form(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,  # Membuka model ini sendiri
            'res_id': self.id,
            'view_mode': 'form',
            'view_type': 'form',
            'target': 'new', # 'new' = Popup Modal. Ganti 'current' kalau mau pindah halaman full.
            'flags': {'mode': 'readonly'}, # Opsional: Buka sebagai readonly dulu biar aman
        }