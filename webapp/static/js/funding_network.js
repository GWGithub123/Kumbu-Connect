(function () {
  const PIN_RADIUS = 7;

  function escapeHtml(value) {
    return String(value || '').replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]));
  }

  function shortName(name, limit) {
    const text = String(name || '');
    return text.length > limit ? text.slice(0, limit - 1) + '…' : text;
  }

  function settle(transition) {
    return transition.empty() ? Promise.resolve() : transition.end().catch(() => {});
  }

  function prefersReducedMotion() {
    return window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  }

  function mount(options) {
    const d3 = window.d3;
    const container = options.container;
    const svgNode = options.svg;
    const tooltip = options.tooltip;
    const data = options.data || {};
    if (!d3 || !container || !svgNode) {
      return null;
    }

    const allNodes = Array.isArray(data.nodes) ? data.nodes : [];
    const allLinks = Array.isArray(data.links) ? data.links : [];
    const self = allNodes.find(node => node.is_self);
    const nodeById = new Map(allNodes.map(node => [node.id, node]));
    const potentialLinks = self
      ? (data.matchedFunders || [])
        .filter(key => nodeById.has(key) && !allLinks.some(link => link.source === key && link.target === self.id))
        .map(key => ({ source: key, target: self.id, potential: true, weight: 0 }))
      : [];

    const svg = d3.select(svgNode);
    const viewport = svg.append('g');
    const ringLayer = viewport.append('g');
    const linkLayer = viewport.append('g').attr('class', 'grant-network__links');
    const linkLabelLayer = viewport.append('g').attr('class', 'grant-network__link-labels');
    const nodeLayer = viewport.append('g').attr('class', 'grant-network__nodes');
    let fittedK = 1;
    const zoom = d3.zoom().scaleExtent([0.35, 4]).on('zoom', event => {
      viewport.attr('transform', event.transform);
      applyZoomDetail(event.transform.k);
    });
    svg.call(zoom).on('dblclick.zoom', null);
    svg.on('click.background', (event) => {
      if (animating) return;
      const target = event.target;
      if (target && target.closest && target.closest('.grant-node')) return;
      if (typeof options.onBackgroundClick === 'function') options.onBackgroundClick();
    });

    let linkSel = null;
    let linkLabelSel = null;
    let nodeSel = null;
    let currentLinks = [];
    let mode = options.mode || 'all';
    let pinned = '';
    let animating = false;
    const maxTotal = { funder: 1, cbo: 1 };
    allNodes.forEach(node => {
      const total = Number(node.total) || 0;
      if (node.type === 'funder' || node.type === 'cbo') {
        maxTotal[node.type] = Math.max(maxTotal[node.type], total);
      }
    });

    function moneyShare(node) {
      const total = Number(node.total) || 0;
      const cap = node.type === 'funder' ? maxTotal.funder : maxTotal.cbo;
      return total > 0 ? Math.sqrt(total / cap) : 0;
    }

    function radius(node) {
      const boost = options.radiusBoost ?? 1;
      const share = moneyShare(node);
      let value;
      if (node.type === 'funder') {
        value = 18 + 16 * (share || 0.36);
      } else if (node.is_self) {
        value = Math.max(13, 9 + 7 * share);
      } else {
        value = 3.8 + 8 * share;
      }
      return value * boost;
    }

    function linkWidth(link) {
      if (link.potential) return 1.35;
      const weight = Math.max(0, Math.min(1, Number(link.weight) || 0));
      return 1.15 + 4.4 * Math.pow(weight, 0.62);
    }

    function nodeClass(node) {
      if (node.type === 'funder') {
        return 'is-funder' + (node.is_mine ? ' is-mine' : '') + (node.is_viewer ? ' is-viewer' : '');
      }
      if (node.is_self) {
        return 'is-self';
      }
      return node.is_peer || node.is_grantee ? 'is-peer' : 'is-cbo';
    }

    function drawOrder(node) {
      if (node.is_self || node.is_viewer) return 3;
      return node.type === 'funder' ? 2 : (node.is_peer || node.is_grantee ? 1 : 0);
    }

    function visibleGraph() {
      if (mode !== 'mine' || !self) {
        return { nodes: allNodes, links: allLinks };
      }
      const links = allLinks.concat(potentialLinks);
      const keep = new Set([self.id]);
      links.forEach(link => {
        if (link.target === self.id) {
          keep.add(link.source);
        }
      });
      allLinks.forEach(link => {
        if (keep.has(link.source) && nodeById.get(link.source)?.is_mine) {
          keep.add(link.target);
        }
      });
      return {
        nodes: allNodes.filter(node => keep.has(node.id)),
        links: links.filter(link => keep.has(link.source) && keep.has(link.target)),
      };
    }

    function size() {
      const rect = container.getBoundingClientRect();
      return { width: Math.max(rect.width, 320), height: Math.max(rect.height, 320) };
    }

    function neighbours(id) {
      const set = new Set([id]);
      currentLinks.forEach(link => {
        if (link.source.id === id) set.add(link.target.id);
        if (link.target.id === id) set.add(link.source.id);
      });
      return set;
    }

    function highlight(id) {
      if (!nodeSel || animating) {
        return;
      }
        if (!id) {
        nodeSel.classed('is-dim', false).classed('is-lit', false).classed('is-pinned', node => node.id && node.id === pinned);
        linkSel.classed('is-dim', false).classed('is-lit', false);
        if (linkLabelSel) linkLabelSel.classed('is-dim', false).classed('is-lit', false);
        placeDetailLabels();
        return;
      }
      const near = neighbours(id);
      nodeSel
        .classed('is-dim', node => !near.has(node.id) && node.id !== pinned)
        .classed('is-lit', node => node.id === id)
        .classed('is-pinned', node => node.id && node.id === pinned);
      const dimLink = link => link.source.id !== id && link.target.id !== id;
      const litLink = link => link.source.id === id || link.target.id === id;
      linkSel.classed('is-dim', dimLink).classed('is-lit', litLink);
      if (linkLabelSel) linkLabelSel.classed('is-dim', dimLink).classed('is-lit', litLink);
      placeDetailLabels();
    }

    function curveMid(link) {
      const source = link.source;
      const target = link.target;
      const midX = (source.x + target.x) / 2;
      const midY = (source.y + target.y) / 2;
      const bend = 0.12;
      const controlX = midX - (target.y - source.y) * bend;
      const controlY = midY + (target.x - source.x) * bend;
      return {
        x: source.x * 0.25 + controlX * 0.5 + target.x * 0.25,
        y: source.y * 0.25 + controlY * 0.5 + target.y * 0.25,
      };
    }

    let detailDepth = 1;

    function applyZoomDetail(k) {
      detailDepth = fittedK > 0 ? k / fittedK : k;
      svg.classed('is-zoom-names', detailDepth >= 1.22);
      svg.classed('is-zoom-places', detailDepth >= 1.85);
      svg.classed('is-zoom-amounts', detailDepth >= 1.45);
      svg.classed('is-zoom-years', detailDepth >= 2.15);
      placeDetailLabels();
    }

    function screenPoint(x, y) {
      const [sx, sy] = d3.zoomTransform(svgNode).apply([x, y]);
      return { x: sx, y: sy };
    }

    function boxesOverlap(a, b, pad) {
      const gap = pad || 0;
      return !(a.r + gap < b.l || a.l - gap > b.r || a.b + gap < b.t || a.t - gap > b.b);
    }

    function placeDetailLabels() {
      if (!nodeSel || animating) return;
      const transform = d3.zoomTransform(svgNode);
      const { width, height } = size();
      const depth = detailDepth;
      const zoomed = depth >= 1.22;
      const orgsAtRest = Boolean(options.labelOrgsAtRest) && !zoomed;
      const showNames = depth >= 1.22 || orgsAtRest;
      const showPlaces = depth >= 1.85;
      const showAmounts = depth >= 1.35;
      const labelGrow = Math.pow(Math.max(1, depth), 0.5);
      const shrink = labelGrow / Math.max(depth, 0.2);
      const placed = [];
      const circles = [];
      nodeSel.each(node => {
        const point = screenPoint(node.x, node.y);
        const reach = radius(node) * transform.k + 6;
        circles.push({ id: node.id, l: point.x - reach, r: point.x + reach, t: point.y - reach, b: point.y + reach });
      });

      function inFocus(x, y) {
        const dx = (x - width / 2) / (width * 0.36);
        const dy = (y - height / 2) / (height * 0.36);
        return dx * dx + dy * dy <= 1;
      }

      function claim(box, ignoreId) {
        if (box.l < 4 || box.r > width - 4 || box.t < 4 || box.b > height - 46) return false;
        if (placed.some(other => boxesOverlap(box, other, 8))) return false;
        if (circles.some(circle => circle.id !== ignoreId && boxesOverlap(box, circle, 2))) return false;
        placed.push(box);
        return true;
      }

      nodeSel.select('.grant-node__label').classed('is-placed', false).classed('is-culled', false);
      if (linkLabelSel) linkLabelSel.classed('is-placed', false);

      const nodeLabels = [];
      nodeSel.each(function (node) {
        const text = d3.select(this).select('.grant-node__label');
        const baseY = node.type === 'funder'
          ? (node.labelAbove ? -(radius(node) + 24) : radius(node) + 12)
          : radius(node) + 11;
        const point = screenPoint(node.x, node.y + baseY);
        const name = text.select('.grant-node__name').text();
        const wide = Math.min(280, Math.max(84, name.length * 8.6)) * labelGrow;
        const tall = (node.type === 'funder' || (showPlaces && node.place) ? 36 : 18) * labelGrow;
        nodeLabels.push({
          node,
          text,
          baseY,
          point,
          wide,
          tall,
          priority: (node.id === pinned ? 0 : 10) + Math.hypot(point.x - width / 2, point.y - height / 2) / 40 + (zoomed && node.type === 'funder' ? 12 : 0),
          eligible: !node.aside && !d3.select(this).classed('is-dim') && (node.type === 'funder' ? (!zoomed || inFocus(point.x, point.y) || node.id === pinned) : (showNames && (orgsAtRest || inFocus(point.x, point.y) || node.id === pinned))),
        });
      });
      nodeLabels.sort((a, b) => a.priority - b.priority);
      let cboShown = 0;
      let fundersShown = 0;
      nodeLabels.forEach(item => {
        if (!item.eligible) {
          if (zoomed && item.node.type === 'funder') item.text.classed('is-culled', true);
          return;
        }
        if (item.node.type !== 'funder' && cboShown >= (zoomed ? 6 : 8)) return;
        if (zoomed && item.node.type === 'funder' && fundersShown >= 6) {
          item.text.classed('is-culled', true);
          return;
        }
        const shifts = (zoomed ? [[0, 0], [0, -36], [0, 22], [40, 0], [-40, 0]] : [[0, 0]])
          .map(([dx, dy]) => [dx * labelGrow, dy * labelGrow]);
        let placedShift = null;
        shifts.some(([shiftX, dy]) => {
          const half = item.wide / 2;
          const x = item.point.x + shiftX;
          const dx = shiftX + Math.max(8 - (x - half), Math.min(0, width - 8 - (x + half)));
          const box = {
            l: item.point.x - half + dx,
            r: item.point.x + half + dx,
            t: item.point.y - item.tall + dy,
            b: item.point.y + 4 + dy,
          };
          const focused = item.node.type === 'funder' || orgsAtRest || inFocus(item.point.x + dx, item.point.y + dy);
          if (!focused && item.node.id !== pinned) return false;
          if (!claim(box, item.node.id)) return false;
          placedShift = [dx, dy];
          return true;
        });
        if (!placedShift) {
          if (zoomed && item.node.type === 'funder') item.text.classed('is-culled', true);
          return;
        }
        if (item.node.type !== 'funder') {
          item.text.classed('is-placed', true);
          cboShown += 1;
        } else if (zoomed) {
          fundersShown += 1;
        }
        const unit = 1 / Math.max(transform.k, 0.2);
        item.text.attr('transform', `translate(${placedShift[0] * unit},${item.baseY + placedShift[1] * unit}) scale(${shrink})`);
      });

      if (!linkLabelSel) return;
      const linkLabels = [];
      linkLabelSel.each(function (link) {
        const point = curveMid(link);
        const screen = screenPoint(point.x, point.y);
        const lit = d3.select(this).classed('is-lit');
        const major = (Number(link.weight) || 0) >= 0.28;
        linkLabels.push({
          link,
          el: d3.select(this),
          point,
          screen,
          lit,
          major,
          priority: (lit ? 0 : 6) + Math.hypot(screen.x - width / 2, screen.y - height / 2) / 30,
          eligible: !d3.select(this).classed('is-dim') && (lit || (showAmounts && major && inFocus(screen.x, screen.y))),
        });
      });
      linkLabels.sort((a, b) => a.priority - b.priority);
      let linksShown = 0;
      linkLabels.forEach(item => {
        if (!item.eligible || linksShown >= 5) return;
        const amountText = item.link.amount_label || '';
        const yearText = detailDepth >= 2.15
          ? [item.link.years, item.link.grants > 1 ? `${item.link.grants} grants` : ''].filter(Boolean).join(' · ')
          : '';
        const wide = Math.min(240, Math.max(72, Math.max(amountText.length, yearText.length) * 8.2)) * labelGrow;
        const tall = (yearText ? 34 : 18) * labelGrow;
        const shifts = [[0, -12], [0, 18], [0, -40], [0, 36], [28, -12], [-28, -12]]
          .map(([dx, dy]) => [dx * labelGrow, dy * labelGrow]);
        const found = shifts.some(([dx, dy]) => {
          const box = {
            l: item.screen.x - wide / 2 + dx,
            r: item.screen.x + wide / 2 + dx,
            t: item.screen.y - tall + dy,
            b: item.screen.y + 4 + dy,
          };
          if (!claim(box, '')) return false;
          const unit = 1 / Math.max(transform.k, 0.2);
          item.el.classed('is-placed', true).attr('x', 0).attr('y', 0).attr('transform', `translate(${item.point.x + dx * unit},${item.point.y + dy * unit}) scale(${shrink})`);
          item.el.selectAll('tspan').attr('x', 0);
          return true;
        });
        if (found) linksShown += 1;
      });
    }

    function tooltipLines(node) {
      const lines = [`<strong>${escapeHtml(node.name)}${node.is_viewer ? ' (you)' : ''}</strong>`];
      if (node.type === 'funder') {
        lines.push(`Funded ${node.connections} organisation${node.connections === 1 ? '' : 's'}${node.total_label ? ` · ${escapeHtml(node.total_label)}` : ''}`);
        if (node.open_grants) {
          lines.push(`${node.open_grants} open grant${node.open_grants === 1 ? '' : 's'}${options.funderClickHint ? ` · ${options.funderClickHint}` : ''}`);
        }
        if (node.is_mine) {
          lines.push('Has funded your organisation');
        }
      } else {
        if (node.place) lines.push(escapeHtml(node.place));
        if (node.aside) {
          lines.push('No funding recorded yet, so you sit beside the web');
        } else {
          lines.push(`${node.connections} funder${node.connections === 1 ? '' : 's'}${node.total_label ? ` · ${escapeHtml(node.total_label)} received` : ''}`);
        }
        if (node.is_peer) lines.push('Shares a funder with you');
        if (node.is_grantee) lines.push('You have funded them');
        if (!node.is_self && options.cboClickHint) lines.push(options.cboClickHint);
        else if (!node.is_self && node.profile_url) lines.push('Click to preview their profile');
      }
      return lines;
    }

    function moveTooltip(event) {
      if (!tooltip) return;
      const rect = container.getBoundingClientRect();
      const x = Math.min(event.clientX - rect.left + 14, rect.width - 260);
      const y = Math.min(event.clientY - rect.top + 14, rect.height - 90);
      tooltip.style.transform = `translate(${Math.max(8, x)}px, ${Math.max(8, y)}px)`;
    }

    function showTooltip(event, node) {
      if (!tooltip || animating) return;
      tooltip.innerHTML = tooltipLines(node).join('<br>');
      tooltip.hidden = false;
      moveTooltip(event);
    }

    function focusNode(id) {
      const node = nodeSel && nodeSel.data().find(item => item.id === id);
      if (!node) {
        return;
      }
      const { width, height } = size();
      svg.transition().duration(700).call(
        zoom.transform,
        d3.zoomIdentity.translate(width / 2, height / 2).scale(1.5).translate(-node.x, -node.y)
      );
      highlight(id);
    }

    function orderFunders(funders, links) {
      const cbosOf = new Map(funders.map(funder => [funder.id, new Set()]));
      links.forEach(link => {
        if (!link.potential && cbosOf.has(link.source.id)) cbosOf.get(link.source.id).add(link.target.id);
      });
      const shared = (a, b) => [...cbosOf.get(a)].filter(id => cbosOf.get(b).has(id)).length;
      const left = funders.slice().sort((a, b) => (b.connections || 0) - (a.connections || 0));
      const ordered = left.length ? [left.shift()] : [];
      while (left.length) {
        const last = ordered[ordered.length - 1].id;
        left.sort((a, b) => shared(last, b.id) - shared(last, a.id));
        ordered.push(left.shift());
      }
      return ordered;
    }

    function linkPath(link, center) {
      const s = link.source;
      const t = link.target;
      const mx = (s.x + t.x) / 2;
      const my = (s.y + t.y) / 2;
      if (center) {
        const qx = center.x + (mx - center.x) * 0.82;
        const qy = center.y + (my - center.y) * 0.82;
        return `M${s.x},${s.y} Q${qx},${qy} ${t.x},${t.y}`;
      }
      const bend = 0.12;
      const qx = mx - (t.y - s.y) * bend;
      const qy = my + (t.x - s.x) * bend;
      return `M${s.x},${s.y} Q${qx},${qy} ${t.x},${t.y}`;
    }

    function funderAngleMean(cbo, key) {
      let vx = 0;
      let vy = 0;
      currentLinks.forEach(link => {
        if (link.target === cbo && link.source.type === 'funder' && !link.potential) {
          vx += Math.cos(link.source[key]);
          vy += Math.sin(link.source[key]);
        }
      });
      return Math.atan2(vy, vx);
    }

    function layoutRadial(nodes, width, height) {
      const cx = width / 2;
      const cy = height / 2 + 6;
      const ring = Math.max(100, Math.min(width / 2 - 90, (height - 250) / 2));
      ringLayer.selectAll('circle')
        .data([ring, ring * 0.58])
        .join('circle')
        .attr('class', 'grant-network__ring')
        .attr('cx', cx).attr('cy', cy).attr('r', value => value);

      const funders = orderFunders(nodes.filter(node => node.type === 'funder'), currentLinks);
      funders.forEach((funder, index) => {
        funder.angle = -Math.PI / 2 + (index * 2 * Math.PI) / Math.max(funders.length, 1);
        funder.labelAbove = Math.sin(funder.angle) < -0.2;
        funder.x = funder.fx = cx + ring * Math.cos(funder.angle);
        funder.y = funder.fy = cy + ring * Math.sin(funder.angle);
      });
      nodes.filter(node => node.type === 'cbo' && !node.is_self).forEach(cbo => {
        const angle = funderAngleMean(cbo, 'angle');
        const depth = Math.max(0.34, 0.74 - 0.12 * Math.max(0, (cbo.connections || 1) - 1));
        cbo.x = cbo.tx = cx + ring * depth * Math.cos(angle);
        cbo.y = cbo.ty = cy + ring * depth * Math.sin(angle);
      });
      nodes.filter(node => node.is_self).forEach(node => {
        node.x = node.fx = cx;
        node.y = node.fy = cy;
      });

      d3.forceSimulation(nodes)
        .force('x', d3.forceX(node => node.tx ?? node.x).strength(0.3))
        .force('y', d3.forceY(node => node.ty ?? node.y).strength(0.3))
        .force('collide', d3.forceCollide(node => radius(node) + (node.type === 'funder' ? 10 : 3)).iterations(3))
        .stop()
        .tick(260);
      return { x: cx, y: cy };
    }

    function layoutNatural(nodes, width, height) {
      ringLayer.selectAll('circle').remove();
      const cx = width / 2;
      const cy = height / 2;
      const spread = Math.min(width, height) * (options.spread ?? 0.32);
      const funders = orderFunders(nodes.filter(node => node.type === 'funder'), currentLinks);
      funders.forEach((funder, index) => {
        funder.seed = (index * 2 * Math.PI) / Math.max(funders.length, 1);
        funder.labelAbove = false;
        funder.x = cx + spread * Math.cos(funder.seed);
        funder.y = cy + spread * Math.sin(funder.seed);
      });
      const unfunded = nodes.filter(node => node.is_self && !currentLinks.some(link => !link.potential && (link.source === node || link.target === node)));
      const parked = new Set(unfunded);
      const layoutNodes = nodes.filter(node => !parked.has(node));
      layoutNodes.filter(node => node.type === 'cbo').forEach((cbo, index) => {
        const angle = funderAngleMean(cbo, 'seed') + ((index % 7) - 3) * 0.06;
        const depth = spread * (0.75 + 0.1 * (index % 3));
        cbo.x = cx + depth * Math.cos(angle);
        cbo.y = cy + depth * Math.sin(angle);
      });

      const realLinks = currentLinks.filter(link => !link.potential && !parked.has(link.source) && !parked.has(link.target));
      const linkGap = options.linkGap ?? 34;
      const crowd = Math.max(1, Math.sqrt(layoutNodes.length / 24));
      const funderCharge = (options.funderCharge ?? -900) * crowd;
      const funderGap = options.funderGap ?? 30;
      const aspect = Math.max(0.6, Math.min(2.4, width / Math.max(1, height)));
      const fundersOf = new Map();
      realLinks.forEach(link => {
        if (link.source.type !== 'funder') return;
        if (!fundersOf.has(link.target)) fundersOf.set(link.target, []);
        fundersOf.get(link.target).push(link.source);
      });
      const leaves = [...fundersOf.entries()]
        .filter(([cbo, funders]) => funders.length === 1 && !cbo.is_self)
        .map(([cbo, funders]) => ({ cbo, funder: funders[0] }));

      function petals(alpha) {
        let mx = 0;
        let my = 0;
        funders.forEach(funder => { mx += funder.x; my += funder.y; });
        mx /= Math.max(1, funders.length);
        my /= Math.max(1, funders.length);
        leaves.forEach(({ cbo, funder }) => {
          const dx = (funder.x - mx) * aspect ** -0.5;
          const dy = (funder.y - my) * aspect ** 0.5;
          const len = Math.hypot(dx, dy) || 1;
          const reach = radius(funder) + linkGap + radius(cbo) + 14;
          const tx = funder.x + (dx / len) * reach;
          const ty = funder.y + (dy / len) * reach;
          cbo.vx += (tx - cbo.x) * 0.16 * alpha;
          cbo.vy += (ty - cbo.y) * 0.16 * alpha;
        });
      }

      d3.forceSimulation(layoutNodes)
        .force('link', d3.forceLink(realLinks)
          .distance(link => radius(link.source) + linkGap)
          .strength(link => 0.8 / Math.max(1, link.target.connections || 1)))
        .force('charge', d3.forceManyBody().strength(node => node.type === 'funder' ? funderCharge : -45 * crowd))
        .force('collide', d3.forceCollide(node => radius(node) + (node.type === 'funder' ? funderGap : 4)).iterations(3))
        .force('petals', petals)
        .force('x', d3.forceX(cx).strength(0.07 / Math.sqrt(aspect)))
        .force('y', d3.forceY(cy).strength(0.07 * Math.sqrt(aspect)))
        .stop()
        .tick(480);

      if (!layoutNodes.length) {
        unfunded.forEach((node, index) => {
          node.x = cx;
          node.y = cy + index * 48;
          node.aside = true;
        });
        return null;
      }

      const framed = frameNodes(layoutNodes);
      const top = options.padTop ?? 64;
      const bottom = options.padBottom ?? 52;
      const side = options.padSide ?? 16;
      const availW = Math.max(1, width - side * 2);
      const availH = Math.max(1, height - top - bottom);
      const spanX = Math.max(1, framed.maxX - framed.minX);
      const spanY = Math.max(1, framed.maxY - framed.minY);
      const maxScale = options.maxScale ?? 1.4;
      const loosen = options.loosen ?? 1;
      const fitX = availW / spanX;
      const fitY = availH / spanY;
      let scale = Math.min(maxScale, fitX, fitY);
      if (loosen > 1 && layoutNodes.length) {
        const contentX = Math.max(1, framed.contentMaxX - framed.contentMinX);
        const contentY = Math.max(1, framed.contentMaxY - framed.contentMinY);
        const extraX = Math.min(loosen, Math.max(1, (availW / scale - (spanX - contentX)) / contentX));
        const extraY = Math.min(loosen, Math.max(1, (availH / scale - (spanY - contentY)) / contentY));
        if (extraX > 1.01 || extraY > 1.01) {
          const midX = (framed.contentMinX + framed.contentMaxX) / 2;
          const midY = (framed.contentMinY + framed.contentMaxY) / 2;
          layoutNodes.forEach(node => {
            node.x = midX + (node.x - midX) * extraX;
            node.y = midY + (node.y - midY) * extraY;
          });
          const refit = frameNodes(layoutNodes);
          framed.minX = refit.minX;
          framed.maxX = refit.maxX;
          framed.minY = refit.minY;
          framed.maxY = refit.maxY;
          scale = Math.min(scale, availW / Math.max(1, refit.maxX - refit.minX), availH / Math.max(1, refit.maxY - refit.minY));
        }
      }
      const transform = d3.zoomIdentity
        .translate(width / 2, top + availH / 2)
        .scale(scale)
        .translate(-(framed.minX + framed.maxX) / 2, -(framed.minY + framed.maxY) / 2);
      fittedK = scale || 1;
      svg.call(zoom.transform, transform);
      if (unfunded.length) parkBesideWeb(unfunded, layoutNodes, realLinks, transform, width, height, top, bottom, side);
      return null;
    }

    function parkBesideWeb(unfunded, layoutNodes, realLinks, transform, width, height, top, bottom, side) {
      const obstacles = [];
      layoutNodes.forEach(node => {
        const point = transform.apply([node.x, node.y]);
        obstacles.push({ x: point[0], y: point[1], pad: radius(node) * transform.k + 12 });
      });
      realLinks.forEach(link => {
        const source = link.source;
        const target = link.target;
        if (!source || !target) return;
        const mx = (source.x + target.x) / 2;
        const my = (source.y + target.y) / 2;
        const bend = 0.12;
        const qx = mx - (target.y - source.y) * bend;
        const qy = my + (target.x - source.x) * bend;
        for (let step = 1; step <= 7; step += 1) {
          const t = step / 8;
          const u = 1 - t;
          const point = transform.apply([
            u * u * source.x + 2 * u * t * qx + t * t * target.x,
            u * u * source.y + 2 * u * t * qy + t * t * target.y,
          ]);
          obstacles.push({ x: point[0], y: point[1], pad: 16 });
        }
      });
      unfunded.forEach((node, index) => {
        const bubble = radius(node) * transform.k;
        const labelHalf = 74;
        const left = Math.max(side + labelHalf, bubble + 18);
        const right = width - left;
        const yStart = top + bubble + 8;
        const yEnd = height - bottom - bubble - 28;
        const candidates = [];
        for (let y = yStart; y <= yEnd; y += 22) {
          candidates.push([left, y], [right, y]);
        }
        const span = Math.max(1, right - left);
        for (let step = 1; step < 5; step += 1) {
          const x = left + span * (step / 5);
          candidates.push([x, yStart], [x, yEnd]);
        }
        let best = null;
        let bestScore = -Infinity;
        candidates.forEach(([cx, cy]) => {
          if (cx > width - 240 && cy < top + 78) return;
          const box = { l: cx - labelHalf, r: cx + labelHalf, t: cy - bubble - 6, b: cy + bubble + 24 };
          let clearance = Infinity;
          obstacles.forEach(ob => {
            const dx = Math.max(box.l - ob.x, 0, ob.x - box.r);
            const dy = Math.max(box.t - ob.y, 0, ob.y - box.b);
            clearance = Math.min(clearance, Math.hypot(dx, dy) - ob.pad);
          });
          const onLeft = Math.abs(cx - left) < 1;
          const score = (onLeft && clearance >= 12 ? 1000 : 0) + clearance;
          if (score > bestScore) {
            bestScore = score;
            best = [cx, cy + index * 4];
          }
        });
        if (!best) best = [left, yStart];
        const sim = transform.invert(best);
        node.x = sim[0];
        node.y = sim[1];
        node.aside = true;
        obstacles.push({ x: best[0], y: best[1], pad: bubble + labelHalf });
      });
    }

    function frameNodes(nodes) {
      const framed = {
        minX: Infinity,
        maxX: -Infinity,
        minY: Infinity,
        maxY: -Infinity,
        contentMinX: Infinity,
        contentMaxX: -Infinity,
        contentMinY: Infinity,
        contentMaxY: -Infinity,
      };
      nodes.forEach(node => {
        const r = radius(node);
        framed.contentMinX = Math.min(framed.contentMinX, node.x - r);
        framed.contentMaxX = Math.max(framed.contentMaxX, node.x + r);
        framed.contentMinY = Math.min(framed.contentMinY, node.y - r);
        framed.contentMaxY = Math.max(framed.contentMaxY, node.y + r);
        const padX = node.type === 'funder' ? Math.max(r + 8, 80) : r;
        const padBottom = node.type === 'funder' ? r + 32 : r;
        framed.minX = Math.min(framed.minX, node.x - padX);
        framed.maxX = Math.max(framed.maxX, node.x + padX);
        framed.minY = Math.min(framed.minY, node.y - r);
        framed.maxY = Math.max(framed.maxY, node.y + padBottom);
      });
      return framed;
    }

    function render() {
      if (animating) return;
      const { width, height } = size();
      svg.attr('viewBox', `0 0 ${width} ${height}`);
      svg.interrupt();
      fittedK = 1;
      svg.call(zoom.transform, d3.zoomIdentity);
      const graph = visibleGraph();
      const nodes = graph.nodes.map(node => Object.assign({}, node));
      const byId = new Map(nodes.map(node => [node.id, node]));
      currentLinks = graph.links
        .map(link => Object.assign({}, link, { source: byId.get(link.source), target: byId.get(link.target) }))
        .filter(link => link.source && link.target);

      const center = mode === 'mine' && self ? layoutRadial(nodes, width, height) : layoutNatural(nodes, width, height);

      linkSel = linkLayer.selectAll('path')
        .data(currentLinks)
        .join('path')
        .interrupt()
        .attr('class', link => {
          const classes = ['grant-link'];
          if (link.potential) classes.push('grant-link--potential');
          if (link.target.is_self || link.source.is_viewer) classes.push('grant-link--mine');
          return classes.join(' ');
        })
        .attr('stroke-width', linkWidth)
        .attr('d', link => linkPath(link, center))
        .style('transition', null)
        .style('stroke-dasharray', null)
        .style('stroke-dashoffset', null)
        .style('opacity', null);
      linkSel.selectAll('title').remove();
      linkSel.append('title').text(link => link.potential ? 'Open grant that fits your profile' : [link.amount_label, link.years, link.purpose].filter(Boolean).join(' · '));

      const labelledLinks = currentLinks.filter(link => link.amount_label && !link.potential);
      linkLabelSel = linkLabelLayer.selectAll('text')
        .data(labelledLinks, link => `${link.source.id}-${link.target.id}`)
        .join(enter => {
          const text = enter.append('text').attr('class', 'grant-link-label');
          text.append('tspan').attr('class', 'grant-link-label__amount');
          text.append('tspan').attr('class', 'grant-link-label__years').attr('dy', '1.15em');
          return text;
        });
      linkLabelSel.each(function (link) {
        const text = d3.select(this);
        text.attr('x', 0).attr('y', 0).classed('is-major', (Number(link.weight) || 0) >= 0.28);
        text.select('.grant-link-label__amount').attr('x', 0).text(link.amount_label);
        const closer = [link.years, link.grants > 1 ? `${link.grants} grants` : ''].filter(Boolean).join(' · ');
        text.select('.grant-link-label__years').attr('x', 0).text(closer);
      });

      nodeSel = nodeLayer.selectAll('g.grant-node')
        .data(nodes, node => node.id)
        .join(enter => {
          const group = enter.append('g');
          group.append('circle');
          group.append('text').attr('class', 'grant-node__initials').attr('dy', '0.35em');
          const label = group.append('text').attr('class', 'grant-node__label');
          label.append('tspan').attr('class', 'grant-node__name');
          label.append('tspan').attr('class', 'grant-node__sub');
          return group;
        })
        .interrupt()
        .attr('class', node => `grant-node ${nodeClass(node)}`)
        .attr('tabindex', null)
        .attr('transform', node => `translate(${node.x},${node.y})`)
        .style('opacity', null)
        .sort((a, b) => drawOrder(a) - drawOrder(b));
      nodeSel.select('circle').attr('r', radius);
      nodeSel.select('.grant-node__initials')
        .text(node => node.type === 'funder' ? (node.is_viewer ? 'You' : node.initials) : (node.is_self ? 'You' : ''));

      const label = nodeSel.select('.grant-node__label').interrupt().style('opacity', null);
      label.each(function (node) {
        const text = d3.select(this);
        const zoomOnly = node.type !== 'funder' && !node.aside;
        text.classed('is-zoom-only', zoomOnly).classed('is-aside', Boolean(node.aside)).style('opacity', null);
        if (node.aside) {
          const gap = radius(node) + 12;
          text.attr('text-anchor', 'middle').attr('transform', `translate(0,${gap})`);
          text.select('.grant-node__name').attr('x', 0).attr('dy', 0).text('No funding yet');
          text.select('.grant-node__sub').attr('x', 0).attr('dy', '1.15em').text('');
          return;
        }
        if (zoomOnly) {
          const gap = radius(node) + 9;
          text.attr('text-anchor', 'middle').attr('transform', `translate(0,${gap})`);
          text.select('.grant-node__name').attr('x', 0).attr('dy', 0).text(shortName(node.name, 20));
          text.select('.grant-node__sub').attr('x', 0).attr('dy', '1.15em').text(node.place ? shortName(node.place, 22) : '');
          return;
        }
        const gap = radius(node) + 10;
        const y = node.labelAbove ? -gap - 14 : gap + 2;
        text.attr('text-anchor', 'middle').attr('transform', `translate(0,${y})`);
        text.select('.grant-node__name').attr('x', 0).attr('dy', 0).text(shortName(node.name, 24));
        const sub = node.open_grants
          ? `${node.open_grants} open grant${node.open_grants === 1 ? '' : 's'}`
          : `Funded ${node.connections}`;
        text.select('.grant-node__sub').attr('x', 0).attr('dy', '1.25em').text(sub);
      });

      nodeSel
        .on('mouseenter', (event, node) => {
          highlight(node.id);
          showTooltip(event, node);
          if (!animating && options.onNodeHover) options.onNodeHover(node);
        })
        .on('mousemove', moveTooltip)
        .on('mouseleave', event => {
          if (tooltip) tooltip.hidden = true;
          const next = event.relatedTarget;
          const ontoNode = next && next.closest && next.closest('.grant-node');
          if (ontoNode) return;
          highlight(pinned);
          if (!animating && options.onNodeLeave) options.onNodeLeave();
        })
        .on('click', (event, node) => {
          if (animating) return;
          if (node.type === 'funder') {
            if (options.onFunderClick) options.onFunderClick(node, node.id === pinned);
          } else if (!node.is_self && options.onCboClick) {
            options.onCboClick(node);
          }
        });

      highlight(pinned);
    }

    function toGraph(point) {
      const [x, y] = d3.zoomTransform(svgNode).invert([point.x, point.y]);
      return { x, y };
    }

    function startPoints(project) {
      const { width, height } = size();
      const centre = toGraph({ x: width / 2, y: height / 2 });
      const points = new Map();
      nodeSel.each(node => {
        if (node.type !== 'funder') {
          const screen = project ? project(node) : null;
          if (screen) points.set(node.id, toGraph(screen));
        }
      });
      nodeSel.each(node => {
        if (node.type !== 'funder') return;
        const grantees = currentLinks
          .filter(link => link.source === node && points.has(link.target.id))
          .map(link => points.get(link.target.id));
        if (grantees.length) {
          points.set(node.id, {
            x: d3.mean(grantees, point => point.x),
            y: d3.mean(grantees, point => point.y),
          });
        }
      });
      return { points, centre };
    }

    function pinScale(node) {
      return PIN_RADIUS / (radius(node) * d3.zoomTransform(svgNode).k);
    }

    function stagger(node, index) {
      return (index * 37) % 260;
    }

    function pathLength(path) {
      try {
        return path.getTotalLength() || 0;
      } catch (error) {
        return 0;
      }
    }

    function retractLinks() {
      if (!linkSel || linkSel.empty()) {
        return d3.select(svgNode).transition('draw').duration(0);
      }
      linkSel.interrupt('draw');
      linkSel.each(function () {
        const length = pathLength(this);
        this.style.transition = 'none';
        if (length < 1) {
          this.style.opacity = '0';
          return;
        }
        this.style.strokeDasharray = `${length} ${length}`;
        this.style.strokeDashoffset = '0px';
      });
      const sample = linkSel.node();
      if (sample) sample.getBoundingClientRect();
      return linkSel.transition('draw')
        .duration(240)
        .ease(d3.easeCubicOut)
        .style('stroke-dashoffset', function () { return `${pathLength(this)}px`; })
        .style('opacity', '0');
    }

    function hideLinks() {
      linkSel.each(function () {
        const length = this.getTotalLength();
        d3.select(this)
          .style('stroke-dasharray', `${length} ${length}`)
          .style('stroke-dashoffset', length);
      });
    }

    function animateIn(project) {
      render();
      if (prefersReducedMotion() || !nodeSel || nodeSel.empty()) {
        return Promise.resolve();
      }
      animating = true;
      if (tooltip) tooltip.hidden = true;
      const { points, centre } = startPoints(project);
      nodeSel.select('.grant-node__label').style('opacity', 0);
      hideLinks();

      const cbos = nodeSel.filter(node => node.type !== 'funder');
      const funders = nodeSel.filter(node => node.type === 'funder');

      cbos
        .classed('is-flying', node => points.has(node.id))
        .style('opacity', node => points.has(node.id) ? 1 : 0)
        .attr('transform', node => {
          const start = points.get(node.id) || centre;
          return `translate(${start.x},${start.y}) scale(${points.has(node.id) ? pinScale(node) : 0.2})`;
        });
      funders
        .style('opacity', 0)
        .attr('transform', node => {
          const start = points.get(node.id) || centre;
          return `translate(${start.x},${start.y}) scale(0.1)`;
        });

      const cboFlight = cbos.transition('fly')
        .delay((node, index) => 120 + stagger(node, index))
        .duration(950)
        .ease(d3.easeCubicInOut)
        .on('start', function () { d3.select(this).classed('is-flying', false); })
        .style('opacity', 1)
        .attr('transform', node => `translate(${node.x},${node.y}) scale(1)`);

      const funderPop = funders.transition('fly')
        .delay((node, index) => 520 + index * 70)
        .duration(720)
        .ease(d3.easeBackOut.overshoot(1.7))
        .style('opacity', 1)
        .attr('transform', node => `translate(${node.x},${node.y}) scale(1)`);

      const linkDraw = linkSel.transition('draw')
        .delay((link, index) => 1050 + Math.min(index * 9, 420))
        .duration(650)
        .ease(d3.easeCubicOut)
        .style('stroke-dashoffset', 0);

      const labelFade = nodeSel.select('.grant-node__label:not(.is-zoom-only)').transition('fade').delay(1250).duration(400).style('opacity', 1);

      return Promise.all([settle(cboFlight), settle(funderPop), settle(linkDraw), settle(labelFade)]).then(() => {
        linkSel.style('stroke-dasharray', null).style('stroke-dashoffset', null);
        nodeSel.select('.grant-node__label').style('opacity', null);
        animating = false;
        highlight(pinned);
      });
    }

    function animateOut(project) {
      if (prefersReducedMotion() || !nodeSel || nodeSel.empty()) {
        return Promise.resolve();
      }
      animating = true;
      if (tooltip) tooltip.hidden = true;
      nodeSel.classed('is-dim', false).classed('is-lit', false);
      linkSel.classed('is-dim', false).classed('is-lit', false);
      if (linkLabelSel) linkLabelSel.classed('is-dim', false).classed('is-lit', false);
      const { points, centre } = startPoints(project);

      const labelFade = nodeSel.select('.grant-node__label').transition('fade').duration(180).style('opacity', 0);
      if (linkLabelSel) linkLabelSel.interrupt('fade').style('opacity', '0');

      const linkRetract = retractLinks();

      const funderShrink = nodeSel.filter(node => node.type === 'funder').transition('fly')
        .delay((node, index) => 280 + index * 40)
        .duration(480)
        .ease(d3.easeBackIn.overshoot(1.4))
        .style('opacity', 0)
        .attr('transform', node => {
          const end = points.get(node.id) || centre;
          return `translate(${end.x},${end.y}) scale(0.1)`;
        });

      const cboFlight = nodeSel.filter(node => node.type !== 'funder').transition('fly')
        .delay((node, index) => 320 + stagger(node, index))
        .duration(850)
        .ease(d3.easeCubicInOut)
        .on('start', function (node) { d3.select(this).classed('is-flying', points.has(node.id)); })
        .style('opacity', node => points.has(node.id) ? 1 : 0)
        .attr('transform', node => {
          const end = points.get(node.id) || centre;
          return `translate(${end.x},${end.y}) scale(${points.has(node.id) ? pinScale(node) : 0.2})`;
        });

      return Promise.all([settle(labelFade), settle(linkRetract), settle(funderShrink), settle(cboFlight)]).then(() => {
        animating = false;
      });
    }

    function setMode(next) {
      mode = next;
      render();
    }

    function setPinned(id) {
      pinned = id || '';
      highlight(pinned);
    }

    return {
      render,
      setMode,
      setPinned,
      highlight,
      focusNode,
      animateIn,
      animateOut,
      get pinned() { return pinned; },
      get animating() { return animating; },
    };
  }

  window.KumbuFundingNetwork = { mount };
})();
