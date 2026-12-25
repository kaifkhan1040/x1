'use strict';

document.addEventListener('DOMContentLoaded', function () {
  const bundledPdfVfs = window.pdfFonts?.pdfMake?.vfs || window.pdfFonts?.vfs || window.pdfFonts;
  if (window.pdfMake && bundledPdfVfs && !window.pdfMake.vfs?.['Roboto-Regular.ttf']) {
    window.pdfMake.vfs = bundledPdfVfs;
  }

  const table = document.querySelector('.datatables-basic');
  if (!table || typeof DataTable === 'undefined') return;

  const propertyInputs = Array.from(document.querySelectorAll('.discount-property-checkbox'));
  const roomInputs = Array.from(document.querySelectorAll('.discount-room-checkbox'));
  const tenantInputs = Array.from(document.querySelectorAll('.discount-tenant-checkbox'));
  const propertyLabel = document.getElementById('discountPropertyLabel');
  const roomLabel = document.getElementById('discountRoomLabel');
  const tenantLabel = document.getElementById('discountTenantLabel');
  const getExportFilename = function () {
    const start = document.getElementById('discountStartDate')?.value || '';
    const end = document.getElementById('discountEndDate')?.value || '';
    const formatDate = value => {
      if (!value) return '';
      const [year, month, day] = value.split('-').map(Number);
      return new Intl.DateTimeFormat('en-GB', {day: '2-digit', month: 'short', year: 'numeric'}).format(new Date(year, month - 1, day));
    };
    const range = start && end ? `${formatDate(start)} to ${formatDate(end)}` : start ? `From ${formatDate(start)}` : end ? `Through ${formatDate(end)}` : 'All Dates';
    return `Discounts Overview - ${range}`;
  };
  const selected = inputs => inputs.filter(input => input.checked).map(input => String(input.value));

  const dataTable = new DataTable(table, {
    order: [[4, 'desc']],
    columnDefs: [
      {targets:0, className:'control', orderable:false, searchable:false, responsivePriority:1},
      {targets:1, orderable:false, searchable:false, responsivePriority:2},
      {targets:2, visible:false}, // Keep Sr. available to export only.
      {targets:10, orderable:false, searchable:false, responsivePriority:3}
    ],
    select: {style:'multi', selector:'td:nth-child(2)'},
    layout: {
      top2Start: {
        rowClass:'row card-header flex-column flex-md-row border-bottom mx-0 px-3',
        features:[{search:{placeholder:'Search discounts'}}]
      },
      top2End: {features:[{buttons:[
        {
          extend:'collection', className:'btn btn-label-primary dropdown-toggle',
          text:'<span class="d-flex align-items-center gap-2"><i class="icon-base ti tabler-upload icon-xs me-sm-1"></i><span class="d-none d-sm-inline-block">Export</span></span>',
          buttons:[
            {extend:'print',className:'dropdown-item',text:'Print',title:getExportFilename,exportOptions:{columns:[2,3,4,5,6,7,8,9]}},
            {extend:'csv',className:'dropdown-item',text:'CSV',filename:getExportFilename,exportOptions:{columns:[2,3,4,5,6,7,8,9]}},
            {extend:'excel',className:'dropdown-item',text:'Excel',filename:getExportFilename,exportOptions:{columns:[2,3,4,5,6,7,8,9]}},
            {extend:'pdfHtml5',className:'dropdown-item',text:'PDF',filename:getExportFilename,title:getExportFilename,exportOptions:{columns:[2,3,4,5,6,7,8,9]}},
            {extend:'copy',className:'dropdown-item',text:'Copy',exportOptions:{columns:[2,3,4,5,6,7,8,9]}}
          ]
        },
        {
          text:'<span class="d-flex align-items-center gap-2"><i class="icon-base ti tabler-plus icon-sm"></i><span class="d-none d-sm-inline-block">Add New Discount</span></span>',
          className:'create-new btn btn-primary',
          action:function () { window.location.href='/landlord/discount-add'; }
        }
      ]}]},
      topStart:{rowClass:'row mx-0 px-3 my-0 justify-content-between border-bottom',features:[]},
      topEnd:{features:[]},
      bottomStart:{rowClass:'row mx-3 justify-content-between',features:['info']},
      bottomEnd:'paging'
    },
    language:{
      emptyTable:'No discounts recorded yet.',
      paginate:{
        next:'<i class="icon-base ti tabler-chevron-right scaleX-n1-rtl icon-18px"></i>',
        previous:'<i class="icon-base ti tabler-chevron-left scaleX-n1-rtl icon-18px"></i>',
        first:'<i class="icon-base ti tabler-chevrons-left scaleX-n1-rtl icon-18px"></i>',
        last:'<i class="icon-base ti tabler-chevrons-right scaleX-n1-rtl icon-18px"></i>'
      }
    },
    responsive:{
      details:{
        display:DataTable.Responsive.display.modal({header:function () { return 'Discount details'; }}),
        type:'column',
        renderer:function (api, rowIdx, columns) {
          const rows=columns.map(column=>column.title?`<tr><td>${column.title}:</td><td>${column.data}</td></tr>`:'').join('');
          if(!rows) return false;
          const wrapper=document.createElement('div');
          wrapper.className='table-responsive';
          wrapper.innerHTML=`<table class="table"><tbody>${rows}</tbody></table>`;
          return wrapper;
        }
      }
    }
  });

  function refreshLabels() {
    const p=propertyInputs.filter(input=>input.checked);
    const r=roomInputs.filter(input=>input.checked);
    const t=tenantInputs.filter(input=>input.checked);
    propertyLabel.textContent=!p.length?'All properties':p.length===1?p[0].nextElementSibling.textContent.trim():`${p.length} properties selected`;
    roomLabel.textContent=!r.length?'All rooms':r.length===1?r[0].nextElementSibling.textContent.trim():`${r.length} rooms selected`;
    tenantLabel.textContent=!t.length?'All tenants':t.length===1?t[0].nextElementSibling.textContent.trim():`${t.length} tenants selected`;
  }

  function updateRoomOptions() {
    const properties=selected(propertyInputs);
    document.querySelectorAll('.discount-room-option').forEach(option=>{
      option.hidden=properties.length>0&&!properties.includes(String(option.dataset.property));
      if(option.hidden) option.querySelector('.discount-room-checkbox').checked=false;
    });
  }

  DataTable.ext.search.push(function (settings, rowData, rowIndex) {
    if(settings.nTable!==table) return true;
    const row=dataTable.row(rowIndex).node();
    if(!row) return true;
    const start=document.getElementById('discountStartDate').value;
    const end=document.getElementById('discountEndDate').value;
    const date=row.dataset.date||'';
    const dateMatch=(!start||date>=start)&&(!end||date<=end);
    const propertyIds=selected(propertyInputs);
    const roomIds=selected(roomInputs);
    const tenantIds=selected(tenantInputs);
    return dateMatch && (!propertyIds.length||propertyIds.includes(String(row.dataset.propertyId))) &&
      (!roomIds.length||roomIds.includes(String(row.dataset.roomId))) &&
      (!tenantIds.length||tenantIds.includes(String(row.dataset.tenantId)));
  });

  propertyInputs.forEach(input=>input.addEventListener('change',function(){updateRoomOptions();refreshLabels();dataTable.draw();}));
  roomInputs.forEach(input=>input.addEventListener('change',function(){refreshLabels();dataTable.draw();}));
  tenantInputs.forEach(input=>input.addEventListener('change',function(){refreshLabels();dataTable.draw();}));
  ['discountStartDate','discountEndDate'].forEach(id=>document.getElementById(id)?.addEventListener('change',()=>dataTable.draw()));
  document.querySelector('.discount-property-menu')?.addEventListener('click',event=>event.stopPropagation());
  document.querySelector('.discount-room-menu')?.addEventListener('click',event=>event.stopPropagation());
  document.querySelector('.discount-tenant-menu')?.addEventListener('click',event=>event.stopPropagation());
  document.getElementById('clearDiscountPropertyFilter')?.addEventListener('click',function(){
    propertyInputs.forEach(input=>{input.checked=false;});updateRoomOptions();refreshLabels();dataTable.draw();
  });
  document.getElementById('clearDiscountFilters')?.addEventListener('click',function(){
    propertyInputs.concat(roomInputs,tenantInputs).forEach(input=>{input.checked=false;});
    document.getElementById('discountStartDate').value='';
    document.getElementById('discountEndDate').value='';
    updateRoomOptions();refreshLabels();dataTable.draw();
  });

  document.getElementById('discountSelectAll')?.addEventListener('change',function(){
    dataTable.rows({search:'applied'}).nodes().toArray().forEach(row=>{
      const checkbox=row.querySelector('.dt-checkboxes');if(checkbox)checkbox.checked=this.checked;
    });
  });
  table.addEventListener('change',function(event){
    if(!event.target.matches('.dt-checkboxes'))return;
    const visible=dataTable.rows({search:'applied'}).nodes().toArray();
    const selectAll=document.getElementById('discountSelectAll');
    selectAll.checked=visible.length>0&&visible.every(row=>row.querySelector('.dt-checkboxes')?.checked);
  });

  document.querySelectorAll('.discount-delete-form').forEach(form=>form.addEventListener('submit',function(event){
    event.preventDefault();
    Swal.fire({
      title:'Delete this discount?',text:'This discount will be removed from the active list.',icon:'warning',
      showCancelButton:true,confirmButtonText:'Yes, delete',cancelButtonText:'Cancel',
      confirmButtonColor:'#ea5455',cancelButtonColor:'#6c757d',background:'#1e1e1e',color:'#ffffff'
    }).then(result=>{if(result.isConfirmed)form.submit();});
  }));

  refreshLabels();
  setTimeout(function(){
    document.querySelectorAll('.dt-buttons .btn').forEach(element=>element.classList.remove('btn-secondary'));
    document.querySelectorAll('.dt-search .form-control').forEach(element=>{element.classList.remove('form-control-sm');element.classList.add('ms-4');});
    document.querySelectorAll('.dt-layout-table').forEach(element=>element.classList.remove('row','mt-2'));
    document.querySelectorAll('.dt-layout-end').forEach(element=>element.classList.add('mt-0'));
    document.querySelectorAll('.dt-layout-start').forEach(element=>element.classList.add('mt-0'));
    document.querySelectorAll('.dt-layout-full').forEach(element=>{element.classList.remove('col-md','col-12');element.classList.add('table-responsive');});
  },100);
});
