"""Additional native-pixel evidence on coloured-pointer dials, layered on v9-crosscheck."""
import cv2
import numpy as np
from crosscheck import CrosscheckReader


def ink_at_tip(dial):
    """Return pigment support just beyond a visible yellow pointer's tip."""
    height, width = dial.shape[:2]
    side = min(height, width)
    if side < 70:
        return {}
    yy, xx = np.mgrid[:height, :width]
    pivot = np.array([.5 * width, .55 * height])
    radius = np.hypot(xx - pivot[0], yy - pivot[1]) / side
    face = radius < .4
    hue, sat, _ = cv2.split(cv2.cvtColor(dial, cv2.COLOR_BGR2HSV))
    b, g, r = cv2.split(dial.astype(float))
    yellow = (hue >= 15) & (hue <= 40) & (sat > 95) & (r > 70) & (g > 60) & face
    green = ((g - np.maximum(r, b)) > 5)
    strong_green = green & (g - r > 14) & (g - b > 8) & face & (radius > .15)
    if strong_green.sum() < .001 * side**2:
        return {}
    count, regions, stats, _ = cv2.connectedComponentsWithStats(yellow.astype('uint8'))
    if count < 2:
        return {}
    region = 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
    ys, xs = np.where(regions == region)
    radii = radius[ys, xs]
    if len(ys) < .0015 * side**2 or np.ptp(radii) < .055:
        return {}
    far = radii >= np.percentile(radii, 94)
    tip = np.array([np.median(xs[far]), np.median(ys[far])])
    green_fractions, red_fractions = [], []
    for shift in (-.025, 0, .025):
        ray = tip - pivot - [shift * side, 0]
        ray /= max(np.linalg.norm(ray), 1)
        across = np.array([-ray[1], ray[0]])
        pts = np.array([tip + side * (ray * f + across * a)
                        for f in (.018,.027,.036,.045) for a in (-.006,0,.006)])
        x, y = np.rint(pts).astype(int).T
        x, y = x.clip(0,width-1), y.clip(0,height-1)
        green_fractions.append(float(green[y,x].mean()))
        red_fractions.append(float(((r[y,x] - g[y,x] > 6) & (r[y,x] - b[y,x] > 10)).mean()))
    return {'tip_xy':tip.tolist(), 'green_min':min(green_fractions), 'red_min':min(red_fractions)}


class TipReader(CrosscheckReader):
    def refine(self, image, prior, review=None):
        from pressure_disposition import interpret
        result = dict(prior, pressure_reader='v9-tipcheck', previous_state=prior['state'])
        box = prior.get('box')
        if not box or prior.get('reason') not in ('tip_and_ink_disagree','measured_shaft_and_sector'):
            return result
        x, y, X, Y = box
        evidence = ink_at_tip(image[y:Y,x:X])
        result['tip_ink'] = evidence
        if not evidence:
            return result
        state = None
        if (prior['state']=='outside' and prior.get('margin_q',[0])[0] > 0
                and evidence['green_min'] >= 2/3 and evidence['red_min'] <= 1/6):
            margin = self.margins(image,box,full=False)[0]
            result['independent_margin_deg'] = margin
            if margin > 0:
                state = 'inside'
        if (prior['state']=='unreadable' and evidence['red_min'] >= 2/3
                and evidence['green_min'] <= 1/6):
            margins = prior.get('margins_deg') or []
            if len(margins)==18 and sum(v<0 for v in margins)>=12 and margins[0]<0:
                review = review if review is not None else self.external(image,box)
                result['external_review']=review
                if review['state']=='outside':
                    state = 'outside'
        if state:
            result.update(state=state,reason='printed_ink_beyond_pointer_tip',
                          method='native_pigment_and_independent_geometry',inspection=interpret(state))
            result.pop('retake_reason',None)
        return result

    def inspect(self,image):
        return self.refine(image,super().inspect(image))
