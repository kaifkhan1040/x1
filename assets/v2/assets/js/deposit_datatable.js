'use strict';

document.addEventListener('DOMContentLoaded', function () {
  const bundledPdfVfs = window.pdfFonts?.pdfMake?.vfs || window.pdfFonts?.vfs || window.pdfFonts;
  if (window.pdfMake && bundledPdfVfs && !window.pdfMake.vfs?.['Roboto-Regular.ttf']) {
    window.pdfMake.vfs = bundledPdfVfs;
  }

  const table = document.querySelector('.datatables-basic');
  if (!table || typeof DataTable === 'undefined') return;

  const propertyInputs = Array.from(document.querySelectorAll('.deposit-property-checkbox'));
  const roomInputs = Array.from(document.querySelectorAll('.deposit-room-checkbox'));
  const tenantInputs = Array.from(document.querySelectorAll('.deposit-tenant-checkbox'));
  const propertyLabel = document.getElementById('depositPropertyLabel');
  const roomLabel = document.getElementById('depositRoomLabel');
  const tenantLabel = document.getElementById('depositTenantLabel');
  const getExportFilename = function () {
    const start = document.getElementById('depositStartDate')?.value || '';
    const end = document.getElementById('depositEndDate')?.value || '';
    const formatDate = value => {
      if (!value) return '';
      const [year, month, day] = value.split('-').map(Number);
      return new Intl.DateTimeFormat('en-GB', {day: '2-digit', month: 'short', year: 'numeric'}).format(new Date(year, month - 1, day));
    };
    const range = start && end ? `${formatDate(start)} to ${formatDate(end)}` : start ? `From ${formatDate(start)}` : end ? `Through ${formatDate(end)}` : 'All Dates';
    return `Deposits Overview - ${range}`;
  };
  const selectedProperties = () => propertyInputs.filter(input => input.checked).map(input => String(input.value));
  const selectedRooms = () => roomInputs.filter(input => input.checked).map(input => String(input.value));
  const selectedTenants = () => tenantInputs.filter(input => input.checked).map(input => String(input.value));

  const dataTable = new DataTable(table, {
    order: [[3, 'desc']],
    columnDefs: [
      {targets: 0, className: 'control', orderable: false, searchable: false, responsivePriority: 1},
      {targets: 1, orderable: false, searchable: false, responsivePriority: 2},
      {targets: 2, visible: false}, // Keep Sr. available to export only.
      {targets: 9, orderable: false, searchable: false, responsivePriority: 3}
    ],
    select: {style: 'multi', selector: 'td:nth-child(2)'},
    layout: {
      top2Start: {
        rowClass: 'row card-header flex-column flex-md-row border-bottom mx-0 px-3',
        features: [{search: {placeholder: 'Search deposits'}}]
      },
      top2End: {
        features: [{buttons: [
          {
            extend: 'collection',
            className: 'btn btn-label-primary dropdown-toggle',
            text: '<span class="d-flex align-items-center gap-2"><i class="icon-base ti tabler-upload icon-xs me-sm-1"></i><span class="d-none d-sm-inline-block">Export</span></span>',
            buttons: [
              {extend: 'print', className: 'dropdown-item', text: 'Print', title: getExportFilename, exportOptions: {columns: [2, 3, 4, 5, 6, 7, 8]}},
              {extend: 'csv', className: 'dropdown-item', text: 'CSV', filename: getExportFilename, exportOptions: {columns: [2, 3, 4, 5, 6, 7, 8]}},
              {extend: 'excel', className: 'dropdown-item', text: 'Excel', filename: getExportFilename, exportOptions: {columns: [2, 3, 4, 5, 6, 7, 8]}},
              {extend: 'pdfHtml5', className: 'dropdown-item', text: 'PDF', filename: getExportFilename, title: getExportFilename, exportOptions: {columns: [2, 3, 4, 5, 6, 7, 8]}},
              {extend: 'copy', className: 'dropdown-item', text: 'Copy', exportOptions: {columns: [2, 3, 4, 5, 6, 7, 8]}}
            ]
          },
          {
            text: '<span class="d-flex align-items-center gap-2"><i class="icon-base ti tabler-plus icon-sm"></i><span class="d-none d-sm-inline-block">Add New Deposit</span></span>',
            className: 'create-new btn btn-primary',
            action: function () { window.location.href = '/landlord/deposit-add'; }
          }
        ]}]
      },
      topStart: {rowClass: 'row mx-0 px-3 my-0 justify-content-between border-bottom', features: []},
      topEnd: {features: []},
      bottomStart: {rowClass: 'row mx-3 justify-content-between', features: ['info']},
      bottomEnd: 'paging'
    },
    language: {
      emptyTable: 'No deposits recorded yet.',
      paginate: {
        next: '<i class="icon-base ti tabler-chevron-right scaleX-n1-rtl icon-18px"></i>',
        previous: '<i class="icon-base ti tabler-chevron-left scaleX-n1-rtl icon-18px"></i>',
        first: '<i class="icon-base ti tabler-chevrons-left scaleX-n1-rtl icon-18px"></i>',
        last: '<i class="icon-base ti tabler-chevrons-right scaleX-n1-rtl icon-18px"></i>'
      }
    },
    responsive: {
      details: {
        display: DataTable.Responsive.display.modal({
          header: function (row) { return 'Deposit details'; }
        }),
        type: 'column',
        renderer: function (api, rowIdx, columns) {
          const rows = columns.map(function (column) {
            return column.title ? `<tr><td>${column.title}:</td><td>${column.data}</td></tr>` : '';
          }).join('');
          if (!rows) return false;
          const wrapper = document.createElement('div');
          wrapper.className = 'table-responsive';
          wrapper.innerHTML = `<table class="table"><tbody>${rows}</tbody></table>`;
          return wrapper;
        }
      }
    }
  });

  function refreshPropertyLabel() {
    const selected = propertyInputs.filter(input => input.checked);
    if (!selected.length) propertyLabel.textContent = 'All properties';
    else if (selected.length === 1) propertyLabel.textContent = selected[0].nextElementSibling.textContent.trim();
    else propertyLabel.textContent = `${selected.length} properties selected`;
  }

  DataTable.ext.search.push(function (settings, rowData, rowIndex) {
    if (settings.nTable !== table) return true;
    const row = dataTable.row(rowIndex).node();
    if (!row) return true;
    const selected = selectedProperties();
    const propertyMatches = !selected.length || selected.includes(String(row.dataset.propertyId));
    const rooms = selectedRooms();
    const tenants = selectedTenants();
    const startDate = document.getElementById('depositStartDate').value;
    const endDate = document.getElementById('depositEndDate').value;
    const date = row.dataset.paymentDate || '';
    const dateMatches = (!startDate || date >= startDate) && (!endDate || date <= endDate);
    const roomMatches = !rooms.length || rooms.includes(String(row.dataset.roomId));
    const tenantMatches = !tenants.length || tenants.includes(String(row.dataset.tenantId));
    return propertyMatches && roomMatches && tenantMatches && dateMatches;
  });

  function refreshLabels() {
    const selectedPropertyInputs = propertyInputs.filter(input => input.checked);
    propertyLabel.textContent = !selectedPropertyInputs.length ? 'All properties' : selectedPropertyInputs.length === 1 ? selectedPropertyInputs[0].nextElementSibling.textContent.trim() : `${selectedPropertyInputs.length} properties selected`;
    const selectedRoomInputs = roomInputs.filter(input => input.checked);
    roomLabel.textContent = !selectedRoomInputs.length ? 'All rooms' : selectedRoomInputs.length === 1 ? selectedRoomInputs[0].nextElementSibling.textContent.trim() : `${selectedRoomInputs.length} rooms selected`;
    const selectedTenantInputs = tenantInputs.filter(input => input.checked);
    tenantLabel.textContent = !selectedTenantInputs.length ? 'All tenants' : selectedTenantInputs.length === 1 ? selectedTenantInputs[0].nextElementSibling.textContent.trim() : `${selectedTenantInputs.length} tenants selected`;
  }

  function filterRoomsByProperty() {
    const selected = selectedProperties();
    document.querySelectorAll('.deposit-room-option').forEach(option => {
      option.hidden = selected.length > 0 && !selected.includes(String(option.dataset.property));
      if (option.hidden) {
        const checkbox = option.querySelector('.deposit-room-checkbox');
        if (checkbox) checkbox.checked = false;
      }
    });
  }

  propertyInputs.forEach(input => input.addEventListener('change', function () { filterRoomsByProperty(); refreshLabels(); dataTable.draw(); }));
  roomInputs.forEach(input => input.addEventListener('change', function () { refreshLabels(); dataTable.draw(); }));
  tenantInputs.forEach(input => input.addEventListener('change', function () { refreshLabels(); dataTable.draw(); }));
  document.querySelector('.deposit-property-menu')?.addEventListener('click', event => event.stopPropagation());
  document.querySelector('.deposit-room-menu')?.addEventListener('click', event => event.stopPropagation());
  document.querySelector('.deposit-tenant-menu')?.addEventListener('click', event => event.stopPropagation());
  document.getElementById('clearDepositPropertyFilter')?.addEventListener('click', function () {
    propertyInputs.forEach(input => { input.checked = false; });
    filterRoomsByProperty();
    refreshLabels();
    dataTable.draw();
  });
  ['depositStartDate', 'depositEndDate'].forEach(id => document.getElementById(id)?.addEventListener('change', () => dataTable.draw()));
  document.getElementById('clearDepositFilters')?.addEventListener('click', function () {
    propertyInputs.concat(roomInputs, tenantInputs).forEach(input => { input.checked = false; });
    document.getElementById('depositStartDate').value = '';
    document.getElementById('depositEndDate').value = '';
    filterRoomsByProperty();
    refreshLabels();
    dataTable.draw();
  });
  const selectAll = document.getElementById('depositSelectAll');
  selectAll?.addEventListener('change', function () {
    dataTable.rows({search: 'applied'}).nodes().toArray().forEach(row => {
      const checkbox = row.querySelector('.dt-checkboxes');
      if (checkbox) checkbox.checked = selectAll.checked;
    });
  });
  table.addEventListener('change', function (event) {
    if (!event.target.matches('.dt-checkboxes')) return;
    const visible = dataTable.rows({search: 'applied'}).nodes().toArray();
    selectAll.checked = visible.length > 0 && visible.every(row => row.querySelector('.dt-checkboxes')?.checked);
  });
  refreshLabels();

  setTimeout(function () {
    document.querySelectorAll('.dt-buttons .btn').forEach(element => element.classList.remove('btn-secondary'));
    document.querySelectorAll('.dt-search .form-control').forEach(element => {element.classList.remove('form-control-sm'); element.classList.add('ms-4');});
    document.querySelectorAll('.dt-length .form-select').forEach(element => element.classList.remove('form-select-sm'));
    document.querySelectorAll('.dt-layout-table').forEach(element => element.classList.remove('row', 'mt-2'));
    document.querySelectorAll('.dt-layout-end').forEach(element => element.classList.add('mt-0'));
    document.querySelectorAll('.dt-layout-start').forEach(element => element.classList.add('mt-0'));
    document.querySelectorAll('.dt-layout-full').forEach(element => {element.classList.remove('col-md', 'col-12'); element.classList.add('table-responsive');});
  }, 100);
});
