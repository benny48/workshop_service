from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError


class WorkshopService(models.Model):
    _name = 'workshop.service'
    _description = 'Workshop Service Order'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name desc'
    _rec_name = 'name'

    name = fields.Char(
        string='Order Reference',
        required=True,
        copy=False,
        default='New',
        tracking=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Customer',
        required=True,
        tracking=True,
    )
    vehicle_name = fields.Char(string='Vehicle / Equipment', required=True)
    license_plate = fields.Char(string='License Plate / Serial No.')
    technician_id = fields.Many2one(
        'res.users',
        string='Technician',
        tracking=True,
    )
    date_start = fields.Date(string='Service Date', default=fields.Date.today, required=True)
    date_end = fields.Date(string='Estimated End Date')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('in_progress', 'In Progress'),
        ('done', 'Done'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', tracking=True, copy=False)

    line_ids = fields.One2many('workshop.service.line', 'service_id', string='Service Lines')

    total_amount = fields.Float(
        string='Subtotal',
        compute='_compute_total_amount',
        store=True,
    )
    amount_tax = fields.Float(
        string='Tax (11%)',
        compute='_compute_amount_tax',
        store=True,
    )
    amount_total = fields.Float(
        string='Grand Total',
        compute='_compute_amount_total',
        store=True,
    )
    duration_days = fields.Integer(
        string='Duration (Days)',
        compute='_compute_duration_days',
        store=True,
    )

    sale_order_id = fields.Many2one(
        'sale.order', string='Related Sale Order', readonly=True, copy=False,
    )
    picking_id = fields.Many2one(
        'stock.picking', string='Related Picking', readonly=True, copy=False,
    )
    notes = fields.Text(string='Internal Notes')

    @api.depends('line_ids.subtotal')
    def _compute_total_amount(self):
        # pass
        for rec in self:
            rec.total_amount = sum(line.subtotal for line in rec.line_ids)

        ## Menghitung total amount dengan menjumlahkan subtotal dari semua line_ids terkait

    @api.depends('total_amount')
    def _compute_amount_tax(self):
        for rec in self:
            # rec.amount_tax = rec.total_amount * 1.11
            rec.amount_tax = rec.total_amount * 0.11

        ## Menghitung pajak 11% dari total amount (bukan 1.11)


    @api.depends('total_amount', 'amount_tax')
    def _compute_amount_total(self):
        for rec in self:
            rec.amount_total = rec.total_amount + rec.amount_tax

    @api.depends('date_start', 'date_end')
    def _compute_duration_days(self):
        # if self.date_start and self.date_end:
        #     self.duration_days = (self.date_end - self.date_start).days
        # else:
        #     self.duration_days = 0

        for rec in self:
            if rec.date_start and rec.date_end:
                rec.duration_days = max((rec.date_end - rec.date_start).days, 0) # pastikan durasi tidak negatif
            else:
                rec.duration_days = 0

        # Menghitung durasi dalam hari antara date_start dan date_end. Jika salah satu tanggal tidak diisi, durasi dianggap 0.

    def action_confirm(self):
        for rec in self:
            if not rec.line_ids:
                raise UserError('Cannot confirm: please add at least one service line.')
            rec.state = 'confirmed'

    def action_start(self):
        for rec in self:
            if rec.state != 'confirmed':
                raise UserError('Only confirmed orders can be started.')
            rec.state = 'in_progress'

    def action_done(self):
        for rec in self:
            rec.state = 'done'

    def action_cancel(self):
        for rec in self:
            if rec.state == 'done':
                raise UserError('Cannot cancel a completed service order.')
            rec.state = 'cancelled'

    def action_reset_draft(self):
        for rec in self:
            if rec.state != 'cancelled':
                raise UserError('Only cancelled orders can be reset to draft.')
            rec.state = 'draft'

    def action_create_sale_order(self):
        self.ensure_one()
        # raise NotImplementedError('Implementasikan method ini.')
        if self.sale_order_id:
            raise UserError('Sale Order sudah pernah dibuat untuk Service Order ini.')

        if not self.line_ids:
            raise UserError('Tidak bisa membuat Sale Order: tambahkan minimal satu service line.')

        for line in self.line_ids:
            if not line.product_id:
                raise UserError('Semua service line harus memiliki Product / Service sebelum membuat Sale Order.')

        order_lines = []
        for line in self.line_ids:
            order_lines.append((0, 0, {
                'product_id': line.product_id.id,
                'name': line.name or line.product_id.display_name,
                'product_uom_qty': line.qty,
                'price_unit': line.price_unit,
            }))

        sale_order = self.env['sale.order'].create({
            'partner_id': self.partner_id.id,
            'origin': self.name,
            'order_line': order_lines,
        })

        self.sale_order_id = sale_order.id

        return {
            'type': 'ir.actions.act_window',
            'name': 'Sale Order',
            'res_model': 'sale.order',
            'view_mode': 'form',
            'res_id': sale_order.id,
            'target': 'current',
        }

    def action_create_picking(self):
        self.ensure_one()
        # raise NotImplementedError('Implementasikan method ini.')
        if self.picking_id:
            raise UserError('Stock Picking sudah pernah dibuat untuk Service Order ini.')

        part_lines = self.line_ids.filtered(
            lambda line: line.line_type == 'part' and line.product_id
        )

        if not part_lines:
            raise UserError('Tidak ada spare part yang bisa dibuatkan Stock Picking.')

        company = self.env.company

        picking_type = self.env['stock.picking.type'].search([
            ('code', '=', 'outgoing'),
            ('company_id', 'in', [company.id, False]),
        ], limit=1)

        if not picking_type:
            raise UserError('Picking Type Delivery Orders / Outgoing tidak ditemukan untuk company aktif.')

        source_location = picking_type.default_location_src_id
        destination_location = self.partner_id.property_stock_customer

        if not source_location:
            raise UserError('Source Location pada Picking Type Outgoing belum diset.')

        if not destination_location:
            raise UserError('Customer Location pada partner belum tersedia.')

        move_lines = []
        for line in part_lines:
            product = line.product_id

            if product.type not in ('product', 'consu'):
                continue

            move_lines.append((0, 0, {
                'name': line.name or product.display_name,
                'product_id': product.id,
                'product_uom_qty': line.qty,
                'product_uom': line.uom_id.id or product.uom_id.id,
                'location_id': source_location.id,
                'location_dest_id': destination_location.id,
            }))

        if not move_lines:
            raise UserError('Tidak ada produk spare part yang valid untuk dibuatkan Stock Move.')

        picking = self.env['stock.picking'].create({
            'partner_id': self.partner_id.id,
            'picking_type_id': picking_type.id,
            'location_id': source_location.id,
            'location_dest_id': destination_location.id,
            'origin': self.name,
            'move_ids_without_package': move_lines,
        })

        self.picking_id = picking.id

        return {
            'type': 'ir.actions.act_window',
            'name': 'Stock Picking',
            'res_model': 'stock.picking',
            'view_mode': 'form',
            'res_id': picking.id,
            'target': 'current',
        }
