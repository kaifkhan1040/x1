/**
 * DataTables Basic
 */

'use strict';

let fv, offCanvasEl;
document.addEventListener('DOMContentLoaded', function (e) {
  const bundledPdfVfs = window.pdfFonts?.pdfMake?.vfs || window.pdfFonts?.vfs || window.pdfFonts;
  if (window.pdfMake && bundledPdfVfs && !window.pdfMake.vfs?.['Roboto-Regular.ttf']) {
    window.pdfMake.vfs = bundledPdfVfs;
  }

  (function () {
   

    // FlatPickr Initialization & Validation
    const flatpickrDate = document.querySelector('[name="basicDate"]');

    if (flatpickrDate) {
      flatpickrDate.flatpickr({
        enableTime: false,
        monthSelectorType: 'static',
        static: true,
        // See https://flatpickr.js.org/formatting/
        dateFormat: 'm/d/Y',
        // After selecting a date, we need to revalidate the field
        onChange: function () {
          fv.revalidateField('basicDate');
        }
      });
    }
  })();

  // init function
  const dt_basic_table = document.querySelector('.datatables-basic');
  let dt_basic;

  if (dt_basic_table) {
    const currencySymbol = dt_basic_table.dataset.currencySymbol || '';
    const getExportFilename = function () {
      const start = document.querySelector('#payment-start-date')?.value || '';
      const end = document.querySelector('#payment-end-date')?.value || '';
      const formatDate = value => {
        if (!value) return '';
        const [year, month, day] = value.split('-').map(Number);
        return new Intl.DateTimeFormat('en-GB', {day: '2-digit', month: 'short', year: 'numeric'}).format(new Date(year, month - 1, day));
      };
      const range = start && end ? `${formatDate(start)} to ${formatDate(end)}` : start ? `From ${formatDate(start)}` : end ? `Through ${formatDate(end)}` : 'All Dates';
      return `Income Overview - ${range}`;
    };
    let tableTitle = document.createElement('div');
    tableTitle.className = 'income-summary-bar';
    tableTitle.innerHTML = `
      <div class="income-summary-item">
        <span class="income-summary-icon bg-label-primary text-primary"><i class="icon-base ti tabler-receipt"></i></span>
        <div class="income-summary-copy">
          <span class="income-summary-title">Total No of Records</span>
          <div class="income-summary-detail"><span id="payment-total-count">0</span></div>
        </div>
      </div>
      <div class="income-summary-item">
        <span class="income-summary-icon bg-label-warning text-warning"><i class="icon-base ti tabler-currency-dollar"></i></span>
        <div class="income-summary-copy">
          <span class="income-summary-title">Total Amount Received</span>
          <div class="income-summary-detail"><span id="payment-total-amount">${currencySymbol}0.00</span></div>
        </div>
      </div>`;
    dt_basic = new DataTable(dt_basic_table, {
      ajax: {
                    url: '/landlord/payment_list',
                    dataSrc: 'data',
                    data: function (params) {
                      params.start_date = document.querySelector('#payment-start-date')?.value || '';
                      params.end_date = document.querySelector('#payment-end-date')?.value || '';
                      const mode = document.querySelector('#payment-view')?.value || 'date';
                      const activeFilters = document.querySelector(`.payment-filter-view[data-filter-view="${mode}"]`);
                      params.properties = Array.from(activeFilters?.querySelectorAll('.payment-property-filter:checked') || []).map(input => input.value).join(',');
                      params.rooms = Array.from(activeFilters?.querySelectorAll('.payment-room-filter:checked') || []).map(input => input.value).join(',');
                      params.tenants = Array.from(activeFilters?.querySelectorAll('.payment-tenant-filter:checked') || []).map(input => input.value).join('|');
                    }
                },
      columns: [
        { data: null, defaultContent: '', orderable: false }, // checkbox
        { data: 'sr' },
        {
          data: 'date',
          render: function (value, type) {
            if (!value) return '';
            const match = String(value).match(/^(\d{4})-(\d{2})-(\d{2})/);
            if (!match) return value;
            const [, year, month, day] = match;
            return type === 'sort' || type === 'type'
              ? `${year}-${month}-${day}`
              : new Intl.DateTimeFormat('en-GB', {day: '2-digit', month: 'short', year: 'numeric'}).format(new Date(Number(year), Number(month) - 1, Number(day)));
          }
        },
        { data: 'time' },
        { data: 'tenant_name' },
        { data: 'room' },
        { data: 'property' },
        { data: 'amount' },
        { data: 'for' },
        { data: null }
      ],
      columnDefs: [
        { targets: 1, visible: false }, // Keep Sr. available to export only.
        {
          // For Checkboxes
          targets: 0,
          orderable: false,
          searchable: false,
          responsivePriority: 3,
          checkboxes: true,
          render: function (data, type, full, meta) {
           
            return '<input type="checkbox" class="dt-checkboxes form-check-input">';
          },
          checkboxes: {
            selectAllRender: '<input type="checkbox" class="form-check-input">'
          }
        },
        {
          targets: 2,
          render: function (data, type) {
            if (type !== 'display' || !data) return data;
            const date = new Date(data + 'T00:00:00');
            return Number.isNaN(date.getTime())
              ? data
              : date.toLocaleDateString(undefined, { day: '2-digit', month: 'short', year: 'numeric' });
          }
        },
        {
          targets: 3,
          render: function (data, type) {
            if (type !== 'display' || !data) return data;
            const [hours, minutes] = data.split(':');
            const time = new Date();
            time.setHours(Number(hours), Number(minutes), 0, 0);
            return time.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
          }
        },
        {
          targets: 7,
          render: function (data, type) {
            const amount = Number(data) || 0;
            return type === 'display' ? `${currencySymbol}${amount.toFixed(2)}` : amount;
          }
        },
        {
          // Actions
          targets: -1,
          title: 'Actions',
          orderable: false,
          searchable: false,
          render: function (data, type, full, meta) {
            if (type !== 'display') return '';
            const escapeHtml = value => String(value || '').replace(/[&<>"'`]/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;','`':'&#96;'}[char]));
            const tenantName = escapeHtml(full.tenant_name);
            const email = escapeHtml(full.tenant_email);
            const comment = escapeHtml(full.comment_reference);
            const proofUrl = escapeHtml(full.proof_url);
            return (
              `<div class="dropdown">
                <button class="btn btn-sm btn-icon dropdown-toggle hide-arrow" type="button" data-bs-toggle="dropdown" aria-expanded="false" aria-label="Payment actions"><i class="icon-base ti tabler-dots-vertical"></i></button>
                <ul class="dropdown-menu dropdown-menu-end">
                  <li><button class="dropdown-item payment-send-message-button" type="button" data-url="/landlord/payment-message/${full.pk}/" data-tenant="${tenantName}" data-email="${email}" ${email ? '' : 'disabled'}>Send Message</button></li>
                  <li><button class="dropdown-item payment-comment-button" type="button" data-url="/landlord/payment-comment/${full.pk}/" data-payment="${escapeHtml(full.id)}" data-comment="${comment}">Add comment/reference</button></li>
                  <li>${proofUrl ? `<a class="dropdown-item" href="${proofUrl}" target="_blank" rel="noopener">See proof</a>` : '<span class="dropdown-item disabled">See proof</span>'}</li>
                  <li><a class="dropdown-item" href="/landlord/payment-view/${encodeURIComponent(full.id)}/">More Details</a></li>
                  <li><a class="dropdown-item" href="/landlord/payment-update/${full.pk}/">Edit Payment</a></li>
                </ul>
              </div>`
            );
          }
        }
      ],
      select: {
        style: 'multi',
        selector: 'td:nth-child(1)'
      },
      pageLength: 20,
      order: [[2, 'desc']],
      layout: {
        topStart: null,
        topEnd: null,
        top2Start: {
          rowClass: 'row card-header flex-column flex-md-row border-bottom mx-0 px-3',
          features: [tableTitle]
        },
        top2End: {
          features: [
            {
              buttons: [
                {
                  extend: 'collection',
                  className: 'btn btn-label-primary dropdown-toggle me-4',
                  text: '<span class="d-flex align-items-center gap-2"><i class="icon-base ti tabler-upload icon-xs me-sm-1"></i> <span class="d-none d-sm-inline-block">Export</span></span>',
                  buttons: [
                    {
                      extend: 'print',
                      title: getExportFilename,
                      text: `<span class="d-flex align-items-center"><i class="icon-base ti tabler-printer me-1"></i>Print</span>`,
                      className: 'dropdown-item',
                      exportOptions: {
                        columns: [1, 2, 3, 4, 5, 6, 7, 8],
                        format: {
                          body: function (inner, coldex, rowdex) {
                            if (inner && typeof inner === 'object') inner = inner.textContent || inner.innerText || '';
                            inner = String(inner ?? '');
                            if (inner.length <= 0) return inner;

                            // Check if inner is HTML content
                            if (inner.indexOf('<') > -1) {
                              const parser = new DOMParser();
                              const doc = parser.parseFromString(inner, 'text/html');

                              // Get all text content
                              let text = '';

                              // Handle specific elements
                              const userNameElements = doc.querySelectorAll('.user-name');
                              if (userNameElements.length > 0) {
                                userNameElements.forEach(el => {
                                  // Get text from nested structure
                                  const nameText =
                                    el.querySelector('.fw-medium')?.textContent ||
                                    el.querySelector('.d-block')?.textContent ||
                                    el.textContent;
                                  text += nameText.trim() + ' ';
                                });
                              } else {
                                // Get regular text content
                                text = doc.body.textContent || doc.body.innerText;
                              }

                              return text.trim();
                            }

                            return inner;
                          }
                        }
                      },
                      customize: function (win) {
                        win.document.body.style.color = config.colors.headingColor;
                        win.document.body.style.borderColor = config.colors.borderColor;
                        win.document.body.style.backgroundColor = config.colors.bodyBg;
                        const table = win.document.body.querySelector('table');
                        table.classList.add('compact');
                        table.style.color = 'inherit';
                        table.style.borderColor = 'inherit';
                        table.style.backgroundColor = 'inherit';
                      }
                    },
                    {
                      extend: 'csv',
                      filename: getExportFilename,
                      text: `<span class="d-flex align-items-center"><i class="icon-base ti tabler-file-text me-1"></i>Csv</span>`,
                      className: 'dropdown-item',
                      exportOptions: {
                        columns: [1, 2, 3, 4, 5, 6, 7, 8],
                        format: {
                          body: function (inner, coldex, rowdex) {
                            if (inner && typeof inner === 'object') inner = inner.textContent || inner.innerText || '';
                            inner = String(inner ?? '');
                            if (inner.length <= 0) return inner;

                            // Parse HTML content
                            const parser = new DOMParser();
                            const doc = parser.parseFromString(inner, 'text/html');

                            let text = '';

                            // Handle user-name elements specifically
                            const userNameElements = doc.querySelectorAll('.user-name');
                            if (userNameElements.length > 0) {
                              userNameElements.forEach(el => {
                                // Get text from nested structure - try different selectors
                                const nameText =
                                  el.querySelector('.fw-medium')?.textContent ||
                                  el.querySelector('.d-block')?.textContent ||
                                  el.textContent;
                                text += nameText.trim() + ' ';
                              });
                            } else {
                              // Handle other elements (status, role, etc)
                              text = doc.body.textContent || doc.body.innerText;
                            }

                            return text.trim();
                          }
                        }
                      }
                    },
                    {
                      extend: 'excel',
                      filename: getExportFilename,
                      text: `<span class="d-flex align-items-center"><i class="icon-base ti tabler-file-spreadsheet me-1"></i>Excel</span>`,
                      className: 'dropdown-item',
                      exportOptions: {
                        columns: [1, 2, 3, 4, 5, 6, 7, 8],
                        format: {
                          body: function (inner, coldex, rowdex) {
                            if (inner && typeof inner === 'object') inner = inner.textContent || inner.innerText || '';
                            inner = String(inner ?? '');
                            if (inner.length <= 0) return inner;

                            // Parse HTML content
                            const parser = new DOMParser();
                            const doc = parser.parseFromString(inner, 'text/html');

                            let text = '';

                            // Handle user-name elements specifically
                            const userNameElements = doc.querySelectorAll('.user-name');
                            if (userNameElements.length > 0) {
                              userNameElements.forEach(el => {
                                // Get text from nested structure - try different selectors
                                const nameText =
                                  el.querySelector('.fw-medium')?.textContent ||
                                  el.querySelector('.d-block')?.textContent ||
                                  el.textContent;
                                text += nameText.trim() + ' ';
                              });
                            } else {
                              // Handle other elements (status, role, etc)
                              text = doc.body.textContent || doc.body.innerText;
                            }

                            return text.trim();
                          }
                        }
                      }
                    },
                    {
                      extend: 'pdf',
                      filename: getExportFilename,
                      title: getExportFilename,
                      text: `<span class="d-flex align-items-center"><i class="icon-base ti tabler-file-description me-1"></i>Pdf</span>`,
                      className: 'dropdown-item',
                      exportOptions: {
                        columns: [1, 2, 3, 4, 5, 6, 7, 8],
                        format: {
                          body: function (inner, coldex, rowdex) {
                            if (inner && typeof inner === 'object') inner = inner.textContent || inner.innerText || '';
                            inner = String(inner ?? '');
                            if (inner.length <= 0) return inner;

                            // Parse HTML content
                            const parser = new DOMParser();
                            const doc = parser.parseFromString(inner, 'text/html');

                            let text = '';

                            // Handle user-name elements specifically
                            const userNameElements = doc.querySelectorAll('.user-name');
                            if (userNameElements.length > 0) {
                              userNameElements.forEach(el => {
                                // Get text from nested structure - try different selectors
                                const nameText =
                                  el.querySelector('.fw-medium')?.textContent ||
                                  el.querySelector('.d-block')?.textContent ||
                                  el.textContent;
                                text += nameText.trim() + ' ';
                              });
                            } else {
                              // Handle other elements (status, role, etc)
                              text = doc.body.textContent || doc.body.innerText;
                            }

                            return text.trim();
                          }
                        }
                      }
                    },
                    {
                      extend: 'copy',
                      text: `<i class="icon-base ti tabler-copy me-1"></i>Copy`,
                      className: 'dropdown-item',
                      exportOptions: {
                        columns: [1, 2, 3, 4, 5, 6, 7, 8],
                        format: {
                          body: function (inner, coldex, rowdex) {
                            if (inner && typeof inner === 'object') inner = inner.textContent || inner.innerText || '';
                            inner = String(inner ?? '');
                            if (inner.length <= 0) return inner;

                            // Parse HTML content
                            const parser = new DOMParser();
                            const doc = parser.parseFromString(inner, 'text/html');

                            let text = '';

                            // Handle user-name elements specifically
                            const userNameElements = doc.querySelectorAll('.user-name');
                            if (userNameElements.length > 0) {
                              userNameElements.forEach(el => {
                                // Get text from nested structure - try different selectors
                                const nameText =
                                  el.querySelector('.fw-medium')?.textContent ||
                                  el.querySelector('.d-block')?.textContent ||
                                  el.textContent;
                                text += nameText.trim() + ' ';
                              });
                            } else {
                              // Handle other elements (status, role, etc)
                              text = doc.body.textContent || doc.body.innerText;
                            }

                            return text.trim();
                          }
                        }
                      }
                    }
                  ]
                },
                {
                  text: '<span class="d-flex align-items-center gap-2"><i class="icon-base ti tabler-plus icon-sm"></i> <span class="d-none d-sm-inline-block">Add Income</span></span>',
                  className: 'create-new btn btn-primary',
                  action: function (e, dt, node, config) {
                        window.location.href = '/landlord/payment-add';
                    }
                }
              ]
            }
          ]
        },
        topStart: {
          rowClass: 'row mx-0 px-3 my-0 justify-content-between border-bottom',
          features: []
        },
        topEnd: { features: [] },
        bottomStart: {
          rowClass: 'row mx-3 justify-content-between',
          features: ['info']
        },
        bottomEnd: 'paging'
      },
      language: {
        paginate: {
          next: '<i class="icon-base ti tabler-chevron-right scaleX-n1-rtl icon-18px"></i>',
          previous: '<i class="icon-base ti tabler-chevron-left scaleX-n1-rtl icon-18px"></i>',
          first: '<i class="icon-base ti tabler-chevrons-left scaleX-n1-rtl icon-18px"></i>',
          last: '<i class="icon-base ti tabler-chevrons-right scaleX-n1-rtl icon-18px"></i>'
        }
      },
    });

    const updateSummary = function (event, settings, json) {
      if (!json) return;
      const count = document.querySelector('#payment-total-count');
      const amount = document.querySelector('#payment-total-amount');
      if (count) count.textContent = Number(json.total_count || 0).toLocaleString();
      if (amount) amount.textContent = `${currencySymbol}${Number(json.total_amount || 0).toFixed(2)}`;
    };
    dt_basic.on('xhr', updateSummary);

    const reloadPayments = () => dt_basic.ajax.reload();
    document.querySelector('#payment-search')?.addEventListener('input', function () {
      dt_basic.search(this.value).draw();
    });
    ['#payment-start-date', '#payment-end-date'].forEach(selector => {
      document.querySelector(selector)?.addEventListener('change', reloadPayments);
    });
    document.querySelector('#payment-view')?.addEventListener('change', function () {
      const mode = this.value;
      const config = {
        date: {columns:[0,1,2,3,4,5,6,7,8,9], order:[[2,'desc']], propertyTitle:'Property', tenantTitle:'Name'},
        property: {columns:[0,1,2,3,6,7,9], order:[[6,'asc'],[2,'desc']], propertyTitle:'Property Name', tenantTitle:'Name'},
        room: {columns:[0,1,5,6,7,9], order:[[6,'asc'],[5,'asc']], propertyTitle:'Property Name', tenantTitle:'Name'},
        tenant: {columns:[0,1,4,5,6,7,9], order:[[4,'asc'],[5,'asc']], propertyTitle:'Property Name', tenantTitle:'Tenant Name'}
      };
      const selected = config[mode] || config.date;
      const visible = new Set(selected.columns);
      dt_basic.columns().every(function (index) { this.visible(visible.has(index), false); });
      const headers = dt_basic.columns().header().toArray();
      if (headers[6]) headers[6].textContent = selected.propertyTitle;
      if (headers[4]) headers[4].textContent = selected.tenantTitle;
      document.querySelectorAll('.payment-filter-view').forEach(section => section.classList.toggle('d-none', section.dataset.filterView !== mode));
      dt_basic.order(selected.order).draw();
      reloadPayments();
    });
    document.querySelectorAll('.payment-property-filter, .payment-room-filter, .payment-tenant-filter').forEach(input => {
      input.addEventListener('change', function () {
        const section = this.closest('.payment-filter-view');
        if (this.matches('.payment-property-filter')) {
          const propertyIds = Array.from(section.querySelectorAll('.payment-property-filter:checked')).map(item => item.value);
          section.querySelectorAll('.payment-room-filter').forEach(room => {
            room.closest('.form-check').hidden = propertyIds.length > 0 && !propertyIds.includes(room.dataset.property);
            if (room.closest('.form-check').hidden) room.checked = false;
          });
        }
        section.querySelectorAll('.dropdown').forEach(dropdown => {
          const selectedCount = dropdown.querySelectorAll('input[type="checkbox"]:checked').length;
          const label = dropdown.querySelector('.payment-filter-label');
          const defaultLabel = dropdown.querySelector('.payment-property-filter') ? 'Select property' : dropdown.querySelector('.payment-room-filter') ? 'Select room' : 'Select tenant';
          if (label) label.textContent = selectedCount ? `${selectedCount} selected` : defaultLabel;
        });
        reloadPayments();
      });
    });
    document.querySelectorAll('[data-filter-menu]').forEach(menu => menu.addEventListener('click', event => event.stopPropagation()));
    document.querySelector('#payment-clear-filters')?.addEventListener('click', function () {
      document.querySelector('#payment-start-date').value = '';
      document.querySelector('#payment-end-date').value = '';
      document.querySelector('#payment-view').value = 'date';
      document.querySelector('#payment-search').value = '';
      document.querySelectorAll('.payment-filter-view input[type="checkbox"]').forEach(input => { input.checked = false; });
      document.querySelectorAll('.payment-filter-view .payment-filter-label').forEach(label => {
        const dropdown = label.closest('.dropdown');
        label.textContent = dropdown?.querySelector('.payment-property-filter') ? 'Select property' : dropdown?.querySelector('.payment-room-filter') ? 'Select room' : 'Select tenant';
      });
      document.querySelectorAll('.payment-filter-view').forEach(section => section.classList.add('d-none'));
      dt_basic.search('');
      dt_basic.columns().every(function () { this.visible(true, false); });
      const headers = dt_basic.columns().header().toArray();
      if (headers[6]) headers[6].textContent = 'Property';
      if (headers[4]) headers[4].textContent = 'Name';
      dt_basic.order([[2, 'desc']]);
      reloadPayments();
    });

    const messageModal = document.getElementById('paymentMessageModal');
    const commentModal = document.getElementById('paymentCommentModal');
    document.addEventListener('click', function (event) {
      const messageButton = event.target.closest('.payment-send-message-button');
      if (messageButton) {
        document.getElementById('payment-message-form').action = messageButton.dataset.url;
        document.getElementById('payment-message-tenant').textContent = messageButton.dataset.tenant || 'Tenant';
        document.getElementById('payment-message-email').textContent = messageButton.dataset.email ? `(${messageButton.dataset.email})` : '';
        document.getElementById('payment-message-text').value = '';
        bootstrap.Modal.getOrCreateInstance(messageModal).show();
        return;
      }
      const commentButton = event.target.closest('.payment-comment-button');
      if (commentButton) {
        document.getElementById('payment-comment-form').action = commentButton.dataset.url;
        document.getElementById('payment-comment-id').textContent = commentButton.dataset.payment || '';
        document.getElementById('payment-comment-text').value = commentButton.dataset.comment || '';
        bootstrap.Modal.getOrCreateInstance(commentModal).show();
      }
    });

    [['payment-message-form', messageModal], ['payment-comment-form', commentModal]].forEach(([formId, modalElement]) => {
      const form = document.getElementById(formId);
      form?.addEventListener('submit', async function (event) {
        event.preventDefault();
        const submit = form.querySelector('[type="submit"]');
        submit.disabled = true;
        try {
          const response = await fetch(form.action, {method:'POST', body:new FormData(form), headers:{'X-Requested-With':'XMLHttpRequest'}});
          const result = await response.json();
          if (!response.ok) throw new Error(result.error || 'The action could not be completed.');
          bootstrap.Modal.getInstance(modalElement)?.hide();
          if (window.Swal) Swal.fire({toast:true, position:'top-end', icon:'success', title:result.message, showConfirmButton:false, timer:2500});
          reloadPayments();
        } catch (error) {
          if (window.Swal) Swal.fire({icon:'error', title:'Unable to complete action', text:error.message});
          else window.alert(error.message);
        } finally { submit.disabled = false; }
      });
    });

    // Add New record
    // ? Remove/Update this code as per your requirements
  

    //? The 'delete-record' class is necessary for the functionality of the following code.
    document.addEventListener('click', function (e) {
      if (e.target.classList.contains('delete-record')) {
        dt_basic.row(e.target.closest('tr')).remove().draw();
        const modalEl = document.querySelector('.dtr-bs-modal');
        if (modalEl && modalEl.classList.contains('show')) {
          const modal = bootstrap.Modal.getInstance(modalEl);
          modal?.hide();
        }
      }
    });
  }



  // Filter form control to default size
  // ? setTimeout used for multilingual table initialization
  setTimeout(() => {
    const elementsToModify = [
      { selector: '.dt-buttons .btn', classToRemove: 'btn-secondary' },
      { selector: '.dt-search .form-control', classToRemove: 'form-control-sm', classToAdd: 'ms-4' },
      { selector: '.dt-length .form-select', classToRemove: 'form-select-sm' },
      { selector: '.dt-layout-table', classToRemove: 'row mt-2' },
      { selector: '.dt-layout-end', classToAdd: 'mt-0' },
      { selector: '.dt-layout-end .dt-search', classToAdd: 'mt-0 mt-md-6 mb-6' },
      { selector: '.dt-layout-start', classToAdd: 'mt-0' },
      { selector: '.dt-layout-end .dt-buttons', classToAdd: 'mb-0' },
      { selector: '.dt-layout-full', classToRemove: 'col-md col-12', classToAdd: 'table-responsive' }
    ];

    // Delete record
    elementsToModify.forEach(({ selector, classToRemove, classToAdd }) => {
      document.querySelectorAll(selector).forEach(element => {
        if (classToRemove) {
          classToRemove.split(' ').forEach(className => element.classList.remove(className));
        }
        if (classToAdd) {
          classToAdd.split(' ').forEach(className => element.classList.add(className));
        }
      });
    });
  }, 100);
});
