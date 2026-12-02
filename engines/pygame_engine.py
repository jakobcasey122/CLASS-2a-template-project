import pygame
import pygame.gfxdraw
import time
import math

from engines.base_engine import BACKGROUND_COLOR, BaseEngine
from audio.pipeline import AudioPipeline


class PygameEngine(BaseEngine): 
    def setup(self) -> None: # these are values to be stored in by update and used in render
        pygame.init()
        self.screen = pygame.display.set_mode((self.width, self.height), pygame.FULLSCREEN | pygame.SCALED)
        pygame.display.set_caption(self.title)

        pygame.mixer.music.load("audio/track.wav")
        pygame.mixer.music.play(-1)

        self.mouse_pos = (0, 0)
        self.clock = pygame.time.Clock()
        self.delta_time = True
        self.isolate_mode = False
        self.performance_mode = False

        # feature storage
        self.features = {}
        self.biggest_bass = 0.0000001 # python cant divide by 0
        self.biggest_mid = 0.0000001
        self.biggest_treble = 0.0000001
        self.biggest_centroid = 0.0000001
        self.biggest_onset = 0.0000001

        self.smallest_bass = 10000000000
        self.smallest_mid = 10000000000
        self.smallest_treble = 10000000000
        self.smallest_centroid = 10000000000
        self.smallest_onset = 10000000000

        self.total_features = 5
        self.total_feature_boxes = 3

        # onset glow 
        self.onset_glow = 0
        self.onset_glow_fade = 2
        self.alpha = 0

        # centroid warmth
        self.centroid_warmth = 0
        self.centroid_warmth_fade = 0

        # features normalised
        self.treble_normalised = 0
        self.mid_normalised = 0
        self.bass_normalised = 0
        self.centroid_normalised = 0
        self.onset_normalised = 0

        # screen space share
        self.total_share = 0
        self.bass_width_share = 0
        self.mid_width_share = 0
        self.treble_width_share = 0

        # smoothing is 1 - math.exp(-rate * delta_time)
        self.smoothing_rate = 5
        self.smooth_bass = self.width / self.total_feature_boxes # the bars slide away from equal share, where they would be on frame 0
        self.smooth_treble = self.width / self.total_feature_boxes
        self.smooth_mid = self.width / self.total_feature_boxes

        # feature selection
        self.bass_selection = 1
        self.treble_selection = 2
        self.mid_selection = 3
        self.centroid_selection = 4
        self.onset_selection = 5

        self.selected_feature = 1

        # feature text colours
        self.bass_colour = (92, 0, 69)
        self.treble_colour = (31, 122, 153)
        self.mid_colour = (153, 51, 255)
        self.centroid_colour = (92, 31, 153)
        self.onset_colour = (61, 153, 61)

        # feature box default colours
        self.bass_box_colour = (127, 127, 127)
        self.treble_box_colour = (127, 127, 127)
        self.mid_box_colour = (127, 127, 127)

        # feature box warm colours
        self.bass_box_warm = (110, 0, 35)
        self.treble_box_warm = (170, 140, 10)
        self.mid_box_warm = (170, 80, 0)

        # feature box cold colours
        self.bass_box_cold = (60, 10, 110)
        self.treble_box_cold = (10, 130, 130)
        self.mid_box_cold = (0, 80, 170)

        # feature bar height
        self.feature_height = self.height * 0.75
        self.default_feature_height = self.height * 0.75
        self.smooth_feature_height = self.default_feature_height

        # # amplitude circle
        # self.amp_position_x = 640
        # self.amp_position_y = 360
        # self.amplitude_radius = 100
        # self.circle_speed = 120 

        # buttons
        self.button_left = pygame.Rect(570, 900, 250, 130)
        self.button_right = pygame.Rect(1130, 900, 250, 130)
        self.button_select = pygame.Rect(850, 900, 250, 130)
        self.clicked = False

        # button text
        self.button_font = pygame.font.Font(None, 40) # loads font (none is pygame default)
        self.button_left_text = self.button_font.render("Previous", True, (0, 0, 0)) # text to image
        self.button_right_text = self.button_font.render("Next", True, (0, 0, 0))
        self.button_select_text = self.button_font.render("Select", True, (0, 0, 0))

        # stat sheet and feature text
        self.feature_font = pygame.font.Font(None, 50)

        # dt
        self.dt_warning = False

        # self.dt_print = False
        # self.frame_count = 0
        # self.time_total = 0

    def handle_events(self) -> bool:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                return False
        return True

    def update(self, audio_features: dict) -> None: # update something every frame
        self.features = audio_features 

        # mouse position
        self.mouse_pos = pygame.mouse.get_pos()

        # mouse collision and only allowing 1 click
        if self.button_left.collidepoint(self.mouse_pos): # if they are hovering left button
            if pygame.mouse.get_pressed()[0] == True and self.clicked == False:
                self.selected_feature = self.selected_feature - 1
                if self.selected_feature < 1: # left button on first feature goes to last feature
                    self.selected_feature = self.total_features 
                self.clicked = True
        if self.button_right.collidepoint(self.mouse_pos): # if they are hovering right button
            if pygame.mouse.get_pressed()[0] == True and self.clicked == False:
                self.selected_feature = self.selected_feature + 1
                if self.selected_feature > self.total_features: # right button on last feature goes to first feature
                    self.selected_feature = 1
                self.clicked = True

        if self.button_select.collidepoint(self.mouse_pos): # turns isolation mode on or off by clicking button
            if pygame.mouse.get_pressed()[0] == True and self.clicked == False and self.isolate_mode == False:
                self.isolate_mode = True
                self.clicked = True
            elif pygame.mouse.get_pressed()[0] == True and self.clicked == False and self.isolate_mode == True:
                self.isolate_mode = False
                self.clicked = True

        if self.isolate_mode == True: # changes text inside the select button
            self.button_select_text = self.button_font.render("Deselect", True, (0, 0, 0))
        else: 
            self.button_select_text = self.button_font.render("Select", True, (0, 0, 0))

        # reset click
        if pygame.mouse.get_pressed()[0] == False:
            self.clicked = False

        # feature text has to be updated for feature selection highlight
        if self.isolate_mode == False:
            self.bass_text = self.feature_font.render("  Bass", True, self.bass_colour)
            self.treble_text = self.feature_font.render("  Treble", True, self.treble_colour)
            self.mid_text = self.feature_font.render("  Mid", True, self.mid_colour)
            self.centroid_text = self.feature_font.render("  Centroid", True, self.centroid_colour)
            self.onset_text = self.feature_font.render("  Onset", True, self.onset_colour)

            # stat sheet text doesnt show if isolate mode is off
            self.stat_highest_text = self.feature_font.render("", True, self.bass_colour)
            self.stat_lowest_text = self.feature_font.render("", True, self.bass_colour)
            self.stat_current_text = self.feature_font.render("", True, self.bass_colour)

        # feature selection highlight changes the colour of the text only for the selected feauture
        if self.selected_feature == 1:
            self.bass_colour = (153, 0, 115) # makes the text lighter to show its selected
            self.bass_text = self.feature_font.render(">  Bass", True, self.bass_colour)
        else:
            self.bass_colour = (92, 0, 69)
            self.bass_text = self.feature_font.render("  Bass", True, self.bass_colour)
        if self.selected_feature == 2:
            self.treble_colour = (51, 204, 255)
            self.treble_text = self.feature_font.render(">  Treble", True, self.treble_colour)
        else:
            self.treble_colour = (31, 122, 153)
            self.treble_text = self.feature_font.render("  Treble", True, self.treble_colour)
        if self.selected_feature == 3:
            self.mid_colour = (79, 51, 125)
            self.mid_text = self.feature_font.render(">  Mid", True, self.mid_colour)
        else:
            self.mid_colour = (153, 51, 255)
            self.mid_text = self.feature_font.render("  Mid", True, self.mid_colour)
        if self.selected_feature == 4:
            self.centroid_colour = (102, 255, 102)
            self.centroid_text = self.feature_font.render(">  Centroid", True, self.centroid_colour)
        else:
            self.centroid_colour = (92, 31, 153)
            self.centroid_text = self.feature_font.render("  Centroid", True, self.centroid_colour)
        if self.selected_feature == 5:
            self.onset_colour = (204, 204, 102)
            self.onset_text = self.feature_font.render(">  Onset", True, self.onset_colour)
        else:
            self.onset_colour = (153, 153, 0)
            self.onset_text = self.feature_font.render("  Onset", True, self.onset_colour)

        # dt logic
        if self.delta_time == True:
            dt = self.clock.tick(self.target_fps) / 1000.0 # real time frames
        else:
            dt = 1 / self.target_fps # every frame takes the same time
            if self.dt_warning == False: # a print warning incase i forgor to turn on dt
                print("WARNING: DT is off")
                self.dt_warning = True

        # # amplitutde circle movement & radius logic
        # self.amplitude_radius = 100 + (2700 * self.features.get("amplitude", 0)) # 2700 is my scaler for amplitutude 

        # self.amp_position_x = self.amp_position_x + (self.circle_speed * dt) # means the circle will move the same speed no matter the frame rate
        # if self.amp_position_x > self.width - self.amplitude_radius: # if the circle hits the right border
        #     self.circle_speed = -120
        # elif self.amp_position_x < 0 + self.amplitude_radius: # if the circle hits the left border
        #     self.circle_speed = 120

        # feature storage update
        if self.features.get("bass", 0) > self.biggest_bass:
            self.biggest_bass = self.features.get("bass", 0)
        if self.features.get("treble", 0) > self.biggest_treble:
            self.biggest_treble = self.features.get("treble", 0)
        if self.features.get("mid", 0) > self.biggest_mid:
            self.biggest_mid = self.features.get("mid", 0)
        if self.features.get("centroid", 0) > self.biggest_centroid:
            self.biggest_centroid = self.features.get("centroid", 0)
        if self.features.get("onset", 0) > self.biggest_onset:
            self.biggest_onset = self.features.get("onset", 0)

        if self.features.get("bass", 0) < self.smallest_bass:
            self.smallest_bass = self.features.get("bass", 0)
        if self.features.get("treble", 0) < self.smallest_treble:
            self.smallest_treble = self.features.get("treble", 0)
        if self.features.get("mid", 0) < self.smallest_mid:
            self.smallest_mid = self.features.get("mid", 0)
        if self.features.get("centroid", 0) < self.smallest_centroid:
            self.smallest_centroid = self.features.get("centroid", 0)
        if self.features.get("onset", 0) < self.smallest_onset:
            self.smallest_onset = self.features.get("onset", 0)

        # features normalised update
        if self.biggest_treble > self.smallest_treble:
            # the raw value can't go outside the live smallest or biggest values, the division makes sure it will always be between 0 and 1
            self.treble_normalised = (self.features.get("treble", 0) - self.smallest_treble) / (self.biggest_treble - self.smallest_treble)
        else:
            self.treble_normalised = 0 # stops python from diving by 0 on the first frame
        if self.biggest_bass > self.smallest_bass:
            self.bass_normalised = (self.features.get("bass", 0) - self.smallest_bass) / (self.biggest_bass - self.smallest_bass)
        else:
            self.bass_normalised = 0
        if self.biggest_mid > self.smallest_mid:
            self.mid_normalised = (self.features.get("mid", 0) - self.smallest_mid) / (self.biggest_mid - self.smallest_mid)
        else:
            self.mid_normalised = 0
        if self.biggest_centroid > self.smallest_centroid:
            self.centroid_normalised = (self.features.get("centroid", 0) - self.smallest_centroid) / (self.biggest_centroid - self.smallest_centroid)
        else:
            self.centroid_normalised = 0
        if self.biggest_onset > self.smallest_onset:
            self.onset_normalised = (self.features.get("onset", 0) - self.smallest_onset) / (self.biggest_onset - self.smallest_onset)
        else:
            self.onset_normalised = 0

        # screen space share update
        self.total_share = self.bass_normalised + self.treble_normalised + self.mid_normalised # we need to know what to divide by get individual share           
        if self.total_share > 0: # stops a 0 division
            self.bass_width_share = self.bass_normalised / self.total_share * self.width
            self.treble_width_share = self.treble_normalised / self.total_share * self.width
            self.mid_width_share = self.mid_normalised / self.total_share * self.width
        else: # each rectangle gets an equal share of the screen if its 0 
            self.bass_width_share = self.width / self.total_feature_boxes
            self.treble_width_share = self.width / self.total_feature_boxes
            self.mid_width_share = self.width / self.total_feature_boxes

        # onset glow update
        self.onset_glow = self.onset_glow - self.onset_glow_fade * dt # glow fades over time
        if self.onset_glow < 0: # stops the glow from going below 0
            self.onset_glow = 0
        if self.onset_normalised > self.onset_glow: # jumps to a new glow if its higher than the current glow, for when beats overlsp
            self.onset_glow = self.onset_normalised
        if self.selected_feature == 5 or self.isolate_mode == False:
            self.alpha = int(self.onset_glow * 100) # 100 is strongest glow
        else:
            self.alpha = 0
        self.onset_glow_colour = (255, 255, 255, self.alpha)

        # centroid warmth update
        self.centroid_warmth_fade = self.centroid_normalised * 3 # 3 is the scaler for wamrth change, so the colour is more visible
        if self.centroid_warmth_fade > 1: # pygame's lerp must be between 0 and 1
            self.centroid_warmth_fade = 1
        if self.centroid_warmth_fade < 0:
            self.centroid_warmth_fade = 0
        if self.selected_feature == 4 or self.isolate_mode == False:
            self.centroid_warmth = self.centroid_warmth_fade
        else:
            self.centroid_warmth = 0
        
        # isolate mode logic overwrites screen space share values
        if self.isolate_mode == True and self.selected_feature == 1: 
            self.bass_width_share = self.width
            self.treble_width_share = 0
            self.mid_width_share = 0

            self.bass_text = self.feature_font.render("  Bass", True, self.bass_colour)
            self.treble_text = self.feature_font.render("", True, self.treble_colour)
            self.mid_text = self.feature_font.render("", True, self.mid_colour)
            self.centroid_text = self.feature_font.render("", True, self.centroid_colour)
            self.onset_text = self.feature_font.render("", True, self.onset_colour)


            self.stat_highest_text = self.feature_font.render("Highest: " + str(round(self.biggest_bass, 2)), True, self.bass_colour)
            self.stat_lowest_text = self.feature_font.render("Lowest: " + str(round(self.smallest_bass, 2)), True, self.bass_colour)
            self.stat_current_text = self.feature_font.render("Current: " + str(round(self.features.get("bass", 0), 2)), True, self.bass_colour)

        elif self.isolate_mode == True and self.selected_feature == 2:
            self.bass_width_share = 0
            self.treble_width_share = self.width
            self.mid_width_share = 0

            self.bass_text = self.feature_font.render("", True, self.bass_colour)
            self.treble_text = self.feature_font.render("  Treble", True, self.treble_colour)
            self.mid_text = self.feature_font.render("", True, self.mid_colour)
            self.centroid_text = self.feature_font.render("", True, self.centroid_colour)
            self.onset_text = self.feature_font.render("", True, self.onset_colour)


            self.stat_highest_text = self.feature_font.render("Highest: " + str(round(self.biggest_treble, 2)), True, self.treble_colour)
            self.stat_lowest_text = self.feature_font.render("Lowest: " + str(round(self.smallest_treble, 2)), True, self.treble_colour)
            self.stat_current_text = self.feature_font.render("Current: " + str(round(self.features.get("treble", 0), 2)), True, self.treble_colour)

        elif self.isolate_mode == True and self.selected_feature == 3:
            self.bass_width_share = 0
            self.treble_width_share = 0
            self.mid_width_share = self.width

            self.bass_text = self.feature_font.render("", True, self.bass_colour)
            self.treble_text = self.feature_font.render("", True, self.treble_colour)
            self.mid_text = self.feature_font.render("  Mid", True, self.mid_colour)
            self.centroid_text = self.feature_font.render("", True, self.centroid_colour)
            self.onset_text = self.feature_font.render("", True, self.onset_colour)


            self.stat_highest_text = self.feature_font.render("Highest: " + str(round(self.biggest_mid, 2)), True, self.mid_colour)
            self.stat_lowest_text = self.feature_font.render("Lowest: " + str(round(self.smallest_mid, 2)), True, self.mid_colour)
            self.stat_current_text = self.feature_font.render("Current: " + str(round(self.features.get("mid", 0), 2)), True, self.mid_colour)

        elif self.isolate_mode == True and self.selected_feature == 4:
            self.bass_width_share = self.width / self.total_feature_boxes
            self.treble_width_share = self.width / self.total_feature_boxes
            self.mid_width_share = self.width / self.total_feature_boxes

            self.bass_text = self.feature_font.render("", True, self.bass_colour)
            self.treble_text = self.feature_font.render("", True, self.treble_colour)
            self.mid_text = self.feature_font.render("", True, self.mid_colour)
            self.onset_text = self.feature_font.render("", True, self.onset_colour)     
            self.centroid_text = self.feature_font.render("  Centroid", True, self.centroid_colour)

            self.stat_highest_text = self.feature_font.render("Highest: " + str(round(self.biggest_centroid, 2)), True, self.centroid_colour)
            self.stat_lowest_text = self.feature_font.render("Lowest: " + str(round(self.smallest_centroid, 2)), True, self.centroid_colour)
            self.stat_current_text = self.feature_font.render("Current: " + str(round(self.features.get("centroid", 0), 2)), True, self.centroid_colour)

        elif self.isolate_mode == True and self.selected_feature == 5: 
            self.bass_width_share = 0
            self.treble_width_share = 0
            self.mid_width_share = 0

            self.bass_text = self.feature_font.render("", True, self.bass_colour)
            self.treble_text = self.feature_font.render("", True, self.treble_colour)
            self.mid_text = self.feature_font.render("", True, self.mid_colour)
            self.centroid_text = self.feature_font.render("", True, self.centroid_colour)
            self.onset_text = self.feature_font.render("  Onset", True, self.onset_colour)

            self.stat_highest_text = self.feature_font.render("Highest: " + str(round(self.biggest_onset, 2)), True, self.onset_colour)
            self.stat_lowest_text = self.feature_font.render("Lowest: " + str(round(self.smallest_onset, 2)), True, self.onset_colour)
            self.stat_current_text = self.feature_font.render("Current: " + str(round(self.features.get("onset", 0), 2)), True, self.onset_colour)

        # feature height in isolate mode
        if self.selected_feature == 1 and self.isolate_mode == True:
            self.feature_height = self.bass_normalised * self.default_feature_height
        elif self.selected_feature == 2 and self.isolate_mode == True:
            self.feature_height = self.treble_normalised * self.default_feature_height
        elif self.selected_feature == 3 and self.isolate_mode == True:
            self.feature_height = self.mid_normalised * self.default_feature_height
        else:
            self.feature_height = self.default_feature_height

        # width smoothing   move by this amount       the gap remaining                   smoothing equation, a small amount of the gap
        self.smooth_bass = self.smooth_bass + (self.bass_width_share - self.smooth_bass) * (1 - math.exp(-self.smoothing_rate * dt))
        self.smooth_treble = self.smooth_treble + (self.treble_width_share - self.smooth_treble) * (1 - math.exp(-self.smoothing_rate * dt))
        self.smooth_mid = self.smooth_mid + (self.mid_width_share - self.smooth_mid) * (1 - math.exp(-self.smoothing_rate * dt))

        # height smoothing
        self.smooth_feature_height = self.smooth_feature_height + (self.feature_height - self.smooth_feature_height) * (1 - math.exp(-self.smoothing_rate * dt))
       
        # colour smoothing
        self.centroid_warmth = self.centroid_warmth + (self.centroid_warmth_fade - self.centroid_warmth) * (1 - math.exp(-self.smoothing_rate * dt))
        self.bass_warmth_colour = pygame.Color(self.bass_box_warm).lerp(self.bass_box_cold, self.centroid_warmth)
        self.mid_warmth_colour = pygame.Color(self.mid_box_warm).lerp(self.mid_box_cold, self.centroid_warmth)
        self.treble_warmth_colour = pygame.Color(self.treble_box_warm).lerp(self.treble_box_cold, self.centroid_warmth)
        #                                       start at default colour        change to cold    speed set by warmth value
       
       
       
       
       
        # checking normalisations
        # print("treble normalised: ", round(self.treble_normalised, 2))
        # print("bass normalised: ", round(self.bass_normalised, 2))

        # self.frame_count = self.frame_count + 1
        # self.time_total = self.time_total + dt
        # if self.dt_print == False:
        #     print(dt)
        #     self.dt_print = True
        # if self.time_total >= 1:
        #     fps = self.frame_count / self.time_total
        #     print("FPS " + str(fps))
        #     self.frame_count = 0
        #     self.time_total = 0

    def render(self) -> None: # draw stuff every frame

        t0 = time.perf_counter()

        self.screen.fill(BACKGROUND_COLOR)
        # pygame.gfxdraw.circle(self.screen, int(self.amp_position_x), int(self.amp_position_y), int(self.amplitude_radius), (255, 0, 0))

        # screen share rectangles
        t1 = time.perf_counter()

        pygame.gfxdraw.box(self.screen, pygame.Rect( 
                    0, # where it starts from the left
                    int(self.default_feature_height - self.smooth_feature_height), # where it starts from the top, during isolate mode it uses the feature height to stay at the default height
                    int(self.smooth_bass), # width, doesnt change during isolate mode
                    int(self.smooth_feature_height) # height, changes during isolate mode
                ), 
            self.bass_warmth_colour
        )

        t2 = time.perf_counter()

        pygame.gfxdraw.box(self.screen, pygame.Rect(
                    int(self.smooth_bass), 
                    int(self.default_feature_height - self.smooth_feature_height), 
                    int(self.smooth_treble), 
                    int(self.smooth_feature_height)
                ), 
            self.treble_warmth_colour
        )

        t3 = time.perf_counter()
        
        pygame.gfxdraw.box(self.screen, pygame.Rect(
                    int(self.smooth_bass + self.smooth_treble), 
                    int(self.default_feature_height - self.smooth_feature_height), 
                    int(self.smooth_mid), 
                    int(self.smooth_feature_height)
                ), 
            self.mid_warmth_colour
        )
        
        t4 = time.perf_counter()

        # onset glow rectangle
        if self.alpha > 20:
            pygame.gfxdraw.box(self.screen, pygame.Rect(
                        0, 
                        int(self.default_feature_height - self.smooth_feature_height), 
                        self.width, 
                        int(self.smooth_feature_height)
                    ), 
                self.onset_glow_colour
            )

        t5 = time.perf_counter()

        # buttons
        pygame.gfxdraw.box(self.screen, self.button_left, (255, 255, 0)) # draw button box
        pygame.gfxdraw.box(self.screen, self.button_right, (255, 255, 0))
        pygame.gfxdraw.box(self.screen, self.button_select, (255, 255, 0))

        t6 = time.perf_counter()

        self.screen.blit(self.button_left_text, (self.button_left.x + 75, self.button_left.y + 50)) # draw button text
        self.screen.blit(self.button_right_text, (self.button_right.x + 75, self.button_right.y + 50))
        self.screen.blit(self.button_select_text, (self.button_select.x + 75, self.button_select.y + 50))

        t7 = time.perf_counter()

        # feature text
        self.screen.blit(self.bass_text, (self.width * 0.05, self.height * 0.78))
        self.screen.blit(self.treble_text, (self.width * 0.05, self.height * 0.82))
        self.screen.blit(self.mid_text, (self.width * 0.05, self.height * 0.86))
        self.screen.blit(self.centroid_text, (self.width * 0.05, self.height * 0.90))
        self.screen.blit(self.onset_text, (self.width * 0.05, self.height * 0.94))

        t8 = time.perf_counter()

        # stat sheet text
        self.screen.blit(self.stat_highest_text, (self.width * 0.75, self.height * 0.78))
        self.screen.blit(self.stat_lowest_text, (self.width * 0.75, self.height * 0.82))
        self.screen.blit(self.stat_current_text, (self.width * 0.75, self.height * 0.86))

        t9 = time.perf_counter()

        # print performance mode
        if self.performance_mode == True:
            print("Fill ", round((t1 - t0) * 1000, 2), "ms")
            print("Bass ", round((t2 - t1) * 1000, 2), "ms")
            print("Treble ", round((t3 - t2) * 1000, 2), "ms")
            print("Mid ", round((t4 - t3) * 1000, 2), "ms")
            print("Onset ", round((t5 - t4) * 1000, 2), "ms")
            print("Buttons ", round((t6 - t5) * 1000, 2), "ms")
            print("Button Text ", round((t7 - t6) * 1000, 2), "ms")
            print("Feature Text ", round((t8 - t7) * 1000, 2), "ms")
            print("Stat Sheet Text ", round((t9 - t8) * 1000, 2), "ms")
            print("Headroom ", round((0.01667 - ((t1 - t0) + (t2 - t1) + (t3 - t2) + (t4 - t3) + (t5 - t4) + (t6 - t5) + (t7 - t6) + (t8 - t7) + (t9 - t8))) * 1000, 2), "ms")

        pygame.display.flip()
        

    def teardown(self) -> None:
        pygame.quit()
