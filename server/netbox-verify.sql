select '--- cables';
select d1.name, i1.name, d2.name, i2.name
from dcim_cable c
join dcim_cabletermination t1 on t1.cable_id = c.id and t1.cable_end = 'A'
join dcim_cabletermination t2 on t2.cable_id = c.id and t2.cable_end = 'B'
join dcim_interface i1 on i1.id = t1.termination_id
join dcim_device d1 on d1.id = i1.device_id
join dcim_interface i2 on i2.id = t2.termination_id
join dcim_device d2 on d2.id = i2.device_id
order by 1, 2, 3, 4;
select '--- ip addresses on interfaces';
select d.name, i.name, a.address::text
from ipam_ipaddress a
join dcim_interface i on a.assigned_object_id = i.id
join dcim_device d on d.id = i.device_id
order by 1, 2;
select '--- primary ip';
select d.name, a.address::text
from dcim_device d join ipam_ipaddress a on a.id = d.primary_ip4_id
order by 1;
select '--- primary mac';
select d.name, i.name, m.mac_address::text
from dcim_interface i
join dcim_macaddress m on m.id = i.primary_mac_address_id
join dcim_device d on d.id = i.device_id
order by 1, 2;
select '--- config contexts';
select name, data::text from extras_configcontext order by 1;
select '--- config context sites';
select c.name, s.name
from extras_configcontext c
join extras_configcontext_sites cs on cs.configcontext_id = c.id
join dcim_site s on s.id = cs.site_id
order by 1, 2;
select '--- config context roles';
select c.name, r.name
from extras_configcontext c
join extras_configcontext_roles cr on cr.configcontext_id = c.id
join dcim_devicerole r on r.id = cr.devicerole_id
order by 1, 2;
select '--- interfaces per device';
select d.name, count(*) from dcim_interface i
join dcim_device d on d.id = i.device_id group by 1 order by 1;
select '--- devices';
select d.name, r.name, t.model, s.name
from dcim_device d
join dcim_devicerole r on r.id = d.role_id
join dcim_devicetype t on t.id = d.device_type_id
join dcim_site s on s.id = d.site_id
order by 1;
