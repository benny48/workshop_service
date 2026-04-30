"""
bugfix Task 1:
- Perbaikan depends pada manifest dari sales menjadi sale
- Perbaikan nama model pada field One2many di workshop_service.py dari workshop.service.order menjadi workshop.service
- Perbaikan pada view workshop_service_views.xml untuk field technician_name menjadi technician_id
- workshop_service_line ditambahkan ke __init__.py
- Model customer diubah menjadi res.partner
- Perbaikan pada workshop_service_views.xml untuk tag tree yang sebelumnya list
"""

"""
bugfix Task 2:
- Menghitung total amount dengan menjumlahkan subtotal dari semua line_ids terkait
- Menghitung pajak 11% dari total amount (bukan 1.11)
- Perbaikan compute duration days
"""

Task 3

- action_create_sale_order
- action_create_picking
