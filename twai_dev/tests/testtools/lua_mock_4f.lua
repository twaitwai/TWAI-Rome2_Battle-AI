-- Imitation of the game objects, only as far as the bridge needs them (finds no quirks of the engine)
package.preload["lua_scripts.Battle_Script_Header"] = function() return true end
local function V(x, y, z) return {x = x, y = y or 0, z = z, get_x = function(s) return s.x end, get_y = function(s) return s.y end,
	get_z = function(s) return s.z end, set = function(s, a, b, c) s.x, s.y, s.z = a, b, c end} end
battle_vector = {new = function() return V(0, 0, 0) end}
MOCK = {units = {}, tick = 0}
local function unit(typ, x, z, ship, cav, rng)
	local u = {typ = typ, x = x, z = z, y = 0, men = 100, moving = false, tx = nil, tz = nil}
	u.position = function(s) return V(s.x, s.y, s.z) end
	u.number_of_men_alive = function(s) return s.men end
	u.is_moving = function(s) return s.moving end
	u.has_ships = function(s) return ship end
	u.is_cavalry = function(s) return cav end
	u.is_infantry = function(s) return not ship and not cav end
	u.type = function(s) return s.typ end
	u.bearing = function(s) return 0 end
	u.is_routing = function(s) return false end
	u.missile_range = function(s) return rng or 0 end
	u.ordered_position = function(s) return s.tx and V(s.tx, 0, s.tz) or nil end
	u.can_perform_special_ability = function(s, k) return ship and (k == "hard_10" or k == "hard_20") end
	u.ordered_width = function(s) return 30 end
	MOCK.units[#MOCK.units + 1] = u
	return u
end
local function list(t) return {count = function(s) return #t end, item = function(s, i) return t[i] end} end
function MOCK.setup(kind)
	MOCK.units = {}
	local ai, pl = {}, {}
	if kind == "naval" then
		for i = 1, 3 do ai[#ai + 1] = unit("Gre_Hemolia", 200, -50 + 20 * i, true) end
		for i = 1, 2 do pl[#pl + 1] = unit("Rom_Trireme", -200, -50 + 20 * i, true) end
	else
		ai[#ai + 1] = unit("GAR_Hoplites", 120, 40)
		for i = 1, 5 do ai[#ai + 1] = unit("GAR_Militia", -90 + 10 * i, 80) end
		ai[#ai + 1] = unit("GAR_Archers", 60, 240, false, false, 150)
		for i = 1, 4 do pl[#pl + 1] = unit("Rom_Hastati", -400, 100 + 20 * i) end
	end
	local function army(us)
		local a = {units = function(s) return list(us) end, ships = function(s) return list({}) end}
		a.create_unit_controller = function(s)
			local uc = {us = {}}
			function uc:add_units(u) self.us[#self.us + 1] = u end
			function uc:take_control() end
			function uc:release_control() end
			function uc:highlight(b) end
			function uc:goto_location(v, run) for _, u in ipairs(self.us) do u.tx, u.tz, u.moving = v.x, v.z, true end end
			function uc:goto_location_angle_width(v, a, w, run) self:goto_location(v, run) end
			function uc:attack_unit(t, a, b) for _, u in ipairs(self.us) do u.tx, u.tz, u.moving = t.x, t.z, true end end
			function uc:melee(b) end
			function uc:halt() for _, u in ipairs(self.us) do u.moving = false end end
			function uc:perform_special_ability(k) end
			function uc:attack_building(b) for _, u in ipairs(self.us) do u.tx, u.tz = b.px, b.pz end end
			return uc
		end
		return a
	end
	local alls = {army(pl), army(ai)}   -- player 1, AI 2
	local buildings = {}
	for i = 1, 120 do
		local b = {px = i, pz = -i}
		b.name = function(s) return "greek_fort_piece_" .. i end
		b.position = function(s) return V(s.px, 0, s.pz) end
		b.health = function(s) return 100 end
		buildings[i] = b
	end
	bm = {}
	function bm:alliances() return list({{armies = function() return list({alls[1]}) end}, {armies = function() return list({alls[2]}) end}}) end
	function bm:local_alliance() return 1 end
	function bm:buildings() return list(buildings) end
	function bm:register_repeating_timer(name, ms) MOCK.timer = name end
	battle_manager = {new = function(self, x) return bm end}
	empire_battle = {new = function() return {} end}
end
function MOCK.step()
	MOCK.tick = MOCK.tick + 1
	for _, u in ipairs(MOCK.units) do
		if u.tx then
			local dx, dz = u.tx - u.x, u.tz - u.z
			local d = math.sqrt(dx * dx + dz * dz)
			if d < 3 then u.moving = false; u.tx = nil else u.x, u.z = u.x + dx / d * math.min(d, 4), u.z + dz / d * math.min(d, 4); u.moving = true end
		elseif MOCK.tick > 3 then u.moving = true end
	end
	_G[MOCK.timer]()
end
