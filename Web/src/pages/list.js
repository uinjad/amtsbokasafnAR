import '../styles/main.css';
import { houses, isAvailable } from '../data/houses.js';
import { localize, setPageHeading, t } from '../i18n/index.js';
import { createLanguageSwitch } from '../i18n/language-switch.js';

setPageHeading('listTitle');
document.querySelector('main').prepend(createLanguageSwitch());

const list = document.getElementById('house-list');

for (const house of houses) {
  const address = document.createElement('span');
  address.className = 'address';
  address.textContent = house.address;

  const years = document.createElement('span');
  years.className = 'years';
  years.textContent = house.years;

  const item = document.createElement('li');
  if (isAvailable(house)) {
    const link = document.createElement('a');
    link.href = `house.html?id=${encodeURIComponent(house.id)}`;
    link.append(address, years);
    item.append(link);
  } else {
    const badge = document.createElement('span');
    badge.className = 'coming-soon';
    localize(() => (badge.textContent = t('comingSoon')));
    address.append(badge);
    item.className = 'coming';
    item.append(address, years);
  }
  list.append(item);
}
