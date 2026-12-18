export default {
  "nav": {
    "home": "Home",
    "about": "About",
    "services": "Services",
    "login": "Login"
  },
  "footer": {
    "tagline": "AI-powered smart camera network to detect threats, coordinate responses, and protect communities in real-time.",
    "project": "AmasuIA",
    "home": "Home",
    "aboutProject": "About the project",
    "howItWorks": "How it works",
    "features": "Features",
    "cronograma": "Roadmap",
    "launch": "Launch",
    "technical": "Technical",
    "cases": "Use cases",
    "casesRealtime": "Real-time alerts",
    "casesInvestigate": "Investigate an event",
    "casesFuture": "Upcoming scenarios",
    "casesAll": "View all",
    "docs": "Documentation",
    "sourceCode": "Source Code",
    "download": "Download",
    "support": "Support",
    "legal": "Legal",
    "privacy": "Privacy",
    "terms": "Terms",
    "cookies": "Cookies",
    "legalDisclaimer": "Legal disclaimer",
    "trustEvidence": "Evidence signed and hash-chained",
    "trustLaw": "Designed in compliance with Law No. 29733",
    "trustNoFace": "No facial recognition",
    "rights": "All rights reserved."
  },
  "about": {
    "badge": "The project",
    "title": "The cameras that already exist, turned into evidence",
    "description": "amasuIA was born from a simple question: if half of Peru already has Dahua, Hikvision and EZVIZ cameras installed, why does each one live locked inside its own app? We built the layer that unites them — without replacing hardware and without anyone, not even us, being able to see raw video.",
    "pillars": {
      "vision": {
        "title": "Vision",
        "description": "A federated network of heterogeneous cameras where every new camera increases the collective capacity for prevention — and where citizen evidence counts at a police station."
      },
      "mission": {
        "title": "Mission",
        "description": "Detect and verify incidents with AI at the network edge itself, and turn them into cryptographically signed evidence authorities can use — without mass surveillance."
      },
      "values": {
        "title": "Values",
        "description": "Zero-access by design: neither police, operators, nor amasuIA can see raw video. Only verified evidence fragments, audited and under owner consent."
      }
    },
    "team": {
      "title": "Built in Peru, proven on real hardware",
      "paragraphs": [
        "The pilot runs today on real devices from the Peruvian installed base: an ~S/150 EZVIZ WiFi camera integrated with no modifications (RTSP → edge AI → incident with Ed25519-signed evidence → clip and live-frame through an audited gateway) and a Dahua XVR configured through its own CGI API.",
        "The project is driven by Tectopia Perú within the Yachai ecosystem, advised by a congressional office on the legal framework (Law 29733, Law 30120). The operator/office/company separation is documented and is part of the design, not an ornament."
      ]
    },
    "stats": {
      "impact": {
        "label": "Pilot",
        "value": "Verifiable evidence in production",
        "description": "real Ed25519-signed events with intact hash chain, clips and live-frames served via audited media gateway."
      },
      "coverage": {
        "label": "Coverage target",
        "value": "≥70% of installed base",
        "description": "Dahua, Hikvision, EZVIZ, ONVIF/RTSP and XVR — field-validated with a S/150 consumer camera."
      },
      "collaboration": {
        "label": "Principle",
        "value": "Evidence, not surveillance",
        "description": "authorities receive signed fragments with a verifiable folio — never open streams or bulk export."
      }
    }
  },
"security": {
    "heading": "Real",
    "highlight": "capabilities",
    "description": "What the system does today — no marketing promises.",
    "items": [
      {
        "icon": "Shield",
        "title": "Verified detection",
        "description": "Person, vehicle, animal and critical sounds (gunshot, scream, glass) confirmed by edge AI.",
        "capabilities": [
          "No facial recognition",
          "False-alarm filtering",
          "Audio + video fusion"
        ]
      },
      {
        "icon": "MapPin",
        "title": "Multi-camera correlation",
        "description": "Neighboring cameras relate events by attributes — class, color, direction — across space-time windows.",
        "capabilities": [
          "No biometrics",
          "Configurable window",
          "Per-incident traceability"
        ]
      },
      {
        "icon": "Eye",
        "title": "Continuous monitoring",
        "description": "Native device events (IVS, SMD, ISAPI, ONVIF) plus polling as fallback.",
        "capabilities": [
          "Dahua / Hikvision / ONVIF",
          "Multi-channel XVR",
          "No offline gaps"
        ]
      },
      {
        "icon": "Activity",
        "title": "Zone density",
        "description": "The public sees how many cameras collaborate per area (~1 km) — never exact locations.",
        "capabilities": [
          "Double municipal opt-in",
          "Rounded coordinates",
          "Privacy by default"
        ]
      },
      {
        "icon": "Users",
        "title": "Nearby authorities",
        "description": "Police stations and municipal patrols assignable by geofence to the incident.",
        "capabilities": [
          "Proximity search",
          "Verified fragments only",
          "Audited per-access"
        ]
      },
      {
        "icon": "Lock",
        "title": "Privacy by design",
        "description": "Role-based permissions, signed evidence and a full access log.",
        "capabilities": [
          "Zero-access by default",
          "Ed25519 edge signing",
          "Complete audit log"
        ]
      }
    ]
  },

"hero": {
    "badge": "ama sua + AI — open standard for citizen evidence",
    "title": [
      "Protect your block",
      "while you work",
      "from your laptop."
    ],
    "description": "AmasuIA connects the Dahua, Hikvision, EZVIZ and ONVIF cameras you already have installed. AI runs on your local edge; the cloud only receives verified events — signed and end-to-end encrypted. Not even we can see the raw video.",
    "primaryCta": "View the presentation",
    "secondaryCta": "Connect my Camera",
    "scene": {
      "detection": "Person detected · cam 2",
      "signed": "✓ evidence signed & encrypted"
    },
    "stats": [
      { "value": "12,632", "label": "real events · 0 delivery failures" },
      { "value": "E2E", "label": "end-to-end encrypted evidence" },
      { "value": "0", "label": "raw video exposed" }
    ],
    "slide1": {
      "title": "Edge-verified detection",
      "subtitle": "Local AI confirms the event before anything is uploaded.",
      "alert": "Verified event: person",
      "indicators": {
        "motion": "Device event",
        "analysis": "Local AI verification",
        "alert": "Incident + signed evidence"
      }
    },
    "slide2": {
      "title": "Real-time incident map",
      "subtitle": "Federated cameras correlate events across the zone."
    },
    "slide3": {
      "title": "Evidence-ready complaint",
      "subtitle": "The citizen receives a drafted police report with an integrity folio."
    }
  },

  "privacySummary": {
    "highlights": [
      {
        "icon": "shield",
        "title": "Comprehensive Legal Compliance",
        "description": "We comply with Peru’s Law No. 29733 on personal data protection, the GDPR, and international video surveillance regulations."
      },
      {
        "icon": "eye",
        "title": "Transparent Video Surveillance",
        "description": "We only retain footage related to confirmed incidents. Non-critical frames are discarded automatically to safeguard privacy."
      },
      {
        "icon": "lock",
        "title": "Enterprise-Grade Security",
        "description": "End-to-end encryption (TLS 1.3), hardened storage on AWS, and multi-factor authentication for sensitive access."
      }
    ],
  },
  "terms": {
   "title": {
    "main": "Terms and",
    "highlight": "Conditions"
   },
   "lastUpdatedLabel": "Last updated: December 2026",
   "sections": [
    {
     "heading": "1. Acceptance of the Terms",
     "paragraphs": [
      "By accessing and using amasuIA (hereinafter, \"the System\"), you agree to be legally bound by these Terms and Conditions. If you do not agree with any of these terms, you must not use the System.",
      "amasuIA is an intelligent citizen-surveillance system that connects security cameras with artificial intelligence to detect threats, track incidents and coordinate responses in real time."
     ]
    },
    {
     "heading": "2. System Description",
     "paragraphs": [
      "amasuIA provides the following capabilities:"
     ],
     "list": [
      "Federated network of existing security cameras (Dahua, Hikvision, EZVIZ, ONVIF)",
      "Local event verification with edge AI (people, vehicles, critical sounds)",
      "Multi-camera correlation by attributes, without biometrics",
      "Incident management with signed evidence (snapshot, clip, integrity hash)",
      "Alerts to accredited authorities about verified incidents",
      "Real-time dashboard with incident maps",
      "Public camera-density map by zone (no exact addresses)",
      "Role-based access with audit logging"
     ]
    },
    {
     "heading": "3. System Users",
     "paragraphs": [
      "The System is designed for three types of users:"
     ],
     "cards": [
      {
       "title": "3.1 Citizen Camera Owners",
       "description": "People who register their private security cameras to contribute to the community surveillance network."
      },
      {
       "title": "3.2 Police Authorities",
       "description": "Authorized police personnel who monitor incidents and coordinate responses."
      },
      {
       "title": "3.3 Municipal Administrators",
       "description": "Municipal officials who manage public cameras and oversee the system."
      }
     ]
    },
    {
     "heading": "4. Camera Registration",
     "paragraphs": [
      "To register a camera in the System, the user must:"
     ],
     "list": [
      "Be the legitimate owner of the camera or have the owner's authorization",
      "Provide truthful information about the camera's location",
      "Ensure the camera complies with privacy regulations",
      "Keep the camera operational with a stable connection",
      "Report any change of location or deactivation"
     ]
    },
    {
     "heading": "5. Privacy and Data Protection",
     "paragraphs": [
      "The System processes images and videos that may contain personal data:"
     ],
     "list": [
      {
       "label": "Images with people",
       "description": "Fragments are processed locally at the edge; the system does not perform facial recognition or biometrics."
      },
      {
       "label": "Vehicles",
       "description": "Only general attributes are detected (class, color, direction); no license-plate OCR is performed."
      },
      {
       "label": "Locations",
       "description": "GPS coordinates of cameras and incidents."
      },
      {
       "label": "Recordings",
       "description": "Only confirmed incidents are stored."
      }
     ],
     "link": {
      "prefix": "For more details, see our ",
      "label": "Privacy Policy",
      "href": "/privacy-policy",
      "suffix": "."
     }
    },
    {
     "heading": "6. Acceptable Use",
     "paragraphs": [
      "The user agrees NOT to use the System for:"
     ],
     "list": [
      "Illegal surveillance or invasion of privacy",
      "Discrimination or racial profiling",
      "Harassment or stalking of individuals",
      "Intentionally generating false alarms",
      "Interfering with the operation of the System",
      "Accessing data without authorization",
      "Sharing access credentials"
     ]
    },
    {
     "heading": "7. Detection and Alerts",
     "paragraphs": [
      "The System uses AI to detect threats, however:"
     ],
     "notice": {
      "title": "Limitation of Liability",
      "description": "amasuIA does NOT guarantee detection of 100% of incidents. AI may produce false positives or negatives. Authorities must verify each alert before acting."
     }
    },
    {
     "heading": "8. Camera Owner Responsibilities",
     "list": [
      "Comply with local video-surveillance laws",
      "Post visible \"Video-Monitored Zone\" notices",
      "Not point cameras toward other people's private property",
      "Keep the camera in good working condition",
      "Protect the camera's access credentials",
      "Report any malfunction"
     ]
    },
    {
     "heading": "9. Authority Responsibilities",
     "list": [
      "Verify alerts before proceeding with interventions",
      "Respect privacy protocols when accessing recordings",
      "Update incident status in real time",
      "Not share sensitive information outside the System",
      "Report resolved incidents with appropriate detail"
     ]
    },
    {
     "heading": "10. Limitation of Liability",
     "paragraphs": [
      "amasuIA shall NOT be liable for:"
     ],
     "list": [
      "Incidents not detected by the System",
      "False alarms generated by the AI",
      "Service interruptions due to maintenance or technical failures",
      "Loss of recordings due to hardware failures",
      "Actions taken by authorities based on System alerts",
      "Damages caused by misuse of the System",
      "Privacy violations committed by camera owners"
     ]
    },
    {
     "heading": "11. Intellectual Property",
     "paragraphs": [
      "All software, AI algorithms, interface design and documentation of the System are the exclusive property of amasuIA and are protected by the intellectual-property laws of Peru and international treaties."
     ]
    },
    {
     "heading": "12. Service Termination",
     "paragraphs": [
      "We may suspend or terminate access to the System due to:"
     ],
     "list": [
      "Violation of these Terms and Conditions",
      "Misuse or fraudulent use of the System",
      "User request",
      "Legal or governmental requirement",
      "Discontinuation of the service"
     ]
    },
    {
     "heading": "13. Applicable Law and Jurisdiction",
     "paragraphs": [
      "These Terms shall be governed by and construed in accordance with the laws of the Republic of Peru, including Law No. 29733 on Personal Data Protection. Any dispute shall be subject to the exclusive jurisdiction of the courts of Lima, Peru."
     ]
    },
    {
     "heading": "14. Contact",
     "paragraphs": [
      "For questions about these Terms and Conditions:"
     ],
     "contactInfo": [
      {
       "label": "Email",
       "type": "email",
       "value": "legal@amasuai.pe"
      },
      {
       "label": "Location",
       "type": "location",
       "value": "AmasuIA - Lima, Perú"
      }
     ]
    }
   ],
   "metadata": {
    "updated": "Last updated: December 2026",
    "version": "Version 1.0"
   }
  },

  "privacyPolicy": {
    "title": "Privacy",
    "titleHighlight": "Policy",
    "subtitle": "Personal Data and Video Surveillance Processing",
    "lastUpdated": "Last updated: December 2026",
    "sections": {
      "introduction": {
        "title": "1. Introduction",
        "intro": "AmasuAI (hereinafter, \"the System\") is committed to protecting privacy and personal data processed through our intelligent video surveillance network. This Policy describes how we collect, use, store, and protect personal data in accordance with:",
        "regulations": [
          "Peru's Law No. 29733 - Personal Data Protection Act",
          "Supreme Decree No. 003-2013-JUS - Regulation of Law No. 29733",
          "GDPR (General Data Protection Regulation of the EU)",
          "International video surveillance regulations"
        ],
        "warningTitle": "Important Notice on Video Surveillance",
        "warningText": "This System processes images and videos that may contain biometric data (faces) and other personal information. Processing is conducted exclusively for public safety and crime prevention purposes."
      }
    }
  },
  "cookiePolicy": {
    "title": "Cookie",
    "titleHighlight": "Policy",
    "subtitle": "Transparency on the use of cookies and similar technologies in amasuIA",
    "lastUpdated": "Last updated: December 2026",
    "compliance": "Complies with Law No. 29733 and GDPR",
    "sections": {
      "introduction": {
        "title": "1. What are cookies?",
        "description": "Cookies are small text files stored in your browser when you visit our site. They allow us to:",
        "bullets": [
          "Remember your session and language preferences.",
          "Understand how you interact with the landing page and dashboard.",
          "Protect access to sensitive areas related to surveillance and incidents.",
          "Personalize demos such as the “Protected by amasuIA” badge experience."
        ]
      },
      "cookieTypes": {
        "title": "2. Types of cookies we use",
        "labels": {
          "examples": "Examples:",
          "retention": "Retention:"
        },
        "categories": [
          {
            "title": "Essential Cookies",
            "description": "Required for the core operation of the site and dashboard, including authentication, security, and session maintenance.",
            "examples": [
              "sessionid",
              "csrftoken"
            ],
            "retention": "While the active session lasts."
          },
          {
            "title": "Preference Cookies",
            "description": "Store personalized settings such as language, dark mode, or recently visited sections to enhance your experience.",
            "examples": [
              "language",
              "theme"
            ],
            "retention": "30 days or until you remove them manually."
          },
          {
            "title": "Analytics Cookies",
            "description": "Help us measure campaign performance and site usage so we can prioritize public safety improvements.",
            "examples": [
              "_ga",
              "_gid"
            ],
            "retention": "12 months."
          },
          {
            "title": "Dashboard Performance Cookies",
            "description": "Optimize load times and synchronization of cameras, incidents, and maps inside the operational dashboard.",
            "examples": [
              "cache_dashboard",
              "streaming_prefetch"
            ],
            "retention": "During the session or while necessary caches persist."
          }
        ]
      },
      "consent": {
        "title": "3. Consent and preference panel",
        "paragraphs": [
          "When you enter our landing page, we display an informational banner to choose which cookies to allow. You can change your decision anytime using the “Cookie Preferences” panel located in the footer."
        ],
        "notice": "We are rolling out a granular panel so you can enable or disable non-essential categories individually. In the meantime, follow the manual browser instructions provided below."
      },
      "browserManagement": {
        "title": "4. Managing cookies from your browser",
        "description": "You can delete or block cookies directly from your browser settings. Here are useful links:",
        "links": [
          {
            "label": "Google Chrome",
            "href": "https://support.google.com/chrome/answer/95647"
          },
          {
            "label": "Mozilla Firefox",
            "href": "https://support.mozilla.org/en-US/kb/clear-cookies-and-site-data-firefox"
          },
          {
            "label": "Safari",
            "href": "https://support.apple.com/en-us/HT201265"
          },
          {
            "label": "Microsoft Edge",
            "href": "https://support.microsoft.com/en-us/microsoft-edge/delete-cookies-in-microsoft-edge-63947406-40ac-c3b8-57b9-2a946a29ae09"
          }
        ]
      },
      "ecosystem": {
        "title": "5. Cookies across the amasuIA ecosystem",
        "areas": [
          {
            "title": "Web Landing",
            "description": "We measure interactions to understand interest in products like the “Protected by amasuIA” badge, demos, and forms."
          },
          {
            "title": "Operational Dashboard",
            "description": "Authentication and security cookies maintain sessions for authorities and surveillance operators."
          },
          {
            "title": "Conversational Services",
            "description": "The incident-reporting chatbot may use cookies to remember preferred language and onboarding status."
          }
        ]
      },
      "contact": {
        "title": "6. Contact and questions",
        "description": "For questions about this policy or how we manage cookies and personal data, reach out to:",
        "emailLabel": "Email:",
        "email": "privacidad@amasuai.pe",
        "note": "Suggested subject: “Cookie inquiry”."
      },
      "footer": "Last updated: December 2026 · Version 1.0 · Complies with Law No. 29733 and GDPR"
    }
  },
  "extortionMode": {
    "badge": "Extortion Mode",
    "title": "Silent protection against extortion",
    "subtitle": "When facing extortion threats, amasuIA activates intensive surveillance and coordinates with authorities, without alerting aggressors.",
    "featuresTitle": "Special features activated",
    "featuresDescription": "Extortion mode transforms your camera network into an active protection system.",
    "features": [
      {
        "icon": "AlertTriangle",
        "title": "Silent Activation",
        "description": "Activates without visible notifications. No one will know it's active.",
        "color": "text-red-400"
      },
      {
        "icon": "Eye",
        "title": "Intensified Surveillance",
        "description": "Analysis every 2 seconds detecting suspicious movements.",
        "color": "text-orange-400"
      },
      {
        "icon": "Lock",
        "title": "Encrypted Recording",
        "description": "Automatic cloud backup. Evidence always protected.",
        "color": "text-yellow-400"
      },
      {
        "icon": "Zap",
        "title": "Priority Alert",
        "description": "Incidents escalated to critical priority automatically.",
        "color": "text-amber-400"
      },
      {
        "icon": "Phone",
        "title": "Panic Button",
        "description": "Activates alerts without drawing attention.",
        "color": "text-rose-400"
      },
      {
        "icon": "MapPin",
        "title": "Suspect Tracking",
        "description": "Identifies and tracks repeat visitors.",
        "color": "text-pink-400"
      }
    ],
    "warningTitle": "Why NOT use physical signs?",
    "warningText": "Displaying special protection can alert extortionists. The mode operates in the background without visible signals.",
    "warningBenefits": [
      {
        "icon": "Camera",
        "color": "text-emerald-400",
        "colorText": "text-emerald-300",
        "title": "Invisible surveillance",
        "description": "Cameras operate normally without detectable external changes."
      },
      {
        "icon": "Clock",
        "color": "text-blue-400",
        "colorText": "text-blue-300",
        "title": "Instant activation",
        "description": "Triggered from the dashboard in under 5 seconds."
      },
      {
        "icon": "Users",
        "color": "text-purple-400",
        "colorText": "text-purple-300",
        "title": "Discreet coordination",
        "description": "Authorities receive alerts with no public notifications."
      },
      {
        "icon": "Lock",
        "color": "text-amber-400",
        "colorText": "text-amber-300",
        "title": "Protected evidence",
        "description": "Encrypted backups remain inaccessible to third parties."
      }
    ],
    "benefitsTitle": "Key benefits",
    "benefits": [
      {
        "title": "Protection without exposure",
        "description": "Operates in the background without visible signs."
      },
      {
        "title": "Coordination with prosecutors",
        "description": "Forensic evidence shared automatically."
      },
      {
        "title": "Encrypted support network",
        "description": "Neighbors receive discreet alerts."
      }
    ],
    "ctaTitle": "Need to activate extortion mode?",
    "ctaDescription": "Contact our security team. Activation is immediate and confidential.",
    "ctaButton": "Contact Security Team",
    "ctaPhone": "Email Emergency Support"
  },
"navbar": {
    "brand": "AmasuIA",
    "languageLabel": "Language",
    "more": "More",
    "links": [
      { "label": "Home", "href": "/" },
      { "label": "Use cases", "href": "/casos-de-uso" },
      { "label": "How it works", "href": "/#how-it-works" },
      { "label": "Compatibility", "href": "/compatibilidad" },
      { "label": "Launch", "href": "/lanzamiento" },
      { "label": "Roadmap", "href": "/cronograma" },
      { "label": "Documentation", "href": "/developers" }
    ],
    "extraLinks": [],
    "login": "Log in",
    "cta": "Sign Up",
    "ctaSecondary": "Download"
  },

  "registration": {
    "title": "Create account",
    "email": "Email address",
    "password": "Password",
    "confirm": "Confirm password",
    "rules": {
      "length": "At least 8 characters",
      "upper": "One uppercase letter",
      "lower": "One lowercase letter",
      "digit": "One number",
      "symbol": "One symbol (!@#$…)"
    },
    "rulesError": "The password does not meet all requirements.",
    "mismatch": "Passwords do not match.",
    "duplicate": "This email is registered. Sign in or reset your password.",
    "failure": "Could not create your account. Check your details and try again later.",
    "verify": "Check your email and verify your account before signing in.",
    "saving": "Creating account…"
  },
  "pilot": {
    "badge": "Registration closed for now",
    "title": "We are in Pilot phase",
    "description": "Open registration will be enabled after launch. In the meantime, join the pilot presentation:",
    "eventWhen": "December 18, 2026 · 11:00 am",
    "eventWhere": "Colegio de Ingenieros del Perú — Lima",
    "cta": "Register for the event",
    "close": "Close",
    "loginHint": "Already have an account?",
    "login": "Log in"
  },

  "openSource": {
    "badge": "Open standard",
    "title": "Open source,",
    "highlight": "verifiable by everyone",
    "description": "The citizen-evidence standard and the reference implementation are released as open source: any company, municipality or community can audit them, implement them and build on top. Compatible is proven by running the tests — not by paying for a permit.",
    "cta": "Project on GitHub",
    "note": "Repositories are being released progressively starting today — follow the organization."
  },

"features": {
    "heading": "One shared layer of",
    "highlight": "intelligence",
    "description": "No hardware replacement. No raw-video surveillance.",
    "items": [
      {
        "icon": "Camera",
        "title": "True multi-vendor",
        "description": "Dahua, Hikvision, EZVIZ and ONVIF on one network. Every new camera amplifies collective coverage."
      },
      {
        "icon": "Brain",
        "title": "AI at the edge",
        "description": "Person, vehicle and audio (gunshots, screams) verified on-premises. The cloud receives events, not video."
      },
      {
        "icon": "Shield",
        "title": "Zero-access evidence",
        "description": "Fragments signed (Ed25519), hash-chained and end-to-end encrypted (X25519). Neither the police nor we can read them without your key."
      },
      {
        "icon": "Zap",
        "title": "Alerts in seconds",
        "description": "Event → incident → notification. 72h local buffer if your internet drops; nothing is lost."
      },
      {
        "icon": "Map",
        "title": "Role-based map",
        "description": "The public sees zone density. Exact detail is only for accredited authorities — and you for your own cameras."
      },
      {
        "icon": "CheckCircle",
        "title": "Assisted reporting",
        "description": "Verified evidence becomes a formal drafted police report with integrity folio, ready for the station."
      }
    ]
  },

"howItWorks": {
    "heading": "How it",
    "highlight": "Works",
    "steps": [
      {
        "icon": "Camera",
        "step": "01",
        "title": "Connect what you own",
        "description": "The agent discovers cameras and recorders on your LAN and talks their native protocols — no port forwarding, no new hardware.",
        "details": [
          "Automatic ONVIF discovery",
          "Native Dahua / Hikvision",
          "Direct push where supported"
        ]
      },
      {
        "icon": "Brain",
        "step": "02",
        "title": "The edge verifies",
        "description": "Local AI confirms person, vehicle or critical sound and discards false alarms before anything uploads.",
        "details": [
          "ONNX on CPU, no GPU",
          "Zone and schedule rules",
          "72h local buffer"
        ]
      },
      {
        "icon": "Shield",
        "step": "03",
        "title": "Cloud manages evidence",
        "description": "The verified event creates an incident with snapshot and clip — signed and encrypted. The cloud stores only ciphertext; nobody accesses the live stream.",
        "details": [
          "Multi-camera dedup",
          "Unified timeline",
          "Audited role-based access"
        ]
      },
      {
        "icon": "CheckCircle",
        "step": "04",
        "title": "Backed police report",
        "description": "Authorities receive only the verified fragment; you get a drafted report with attached evidence.",
        "details": [
          "Integrity folio",
          "PolicIA over WhatsApp",
          "Case tracking"
        ]
      }
    ]
  },



}
