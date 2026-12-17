//! Track what actually went down on both Linux desktops. Releases must
//! still work after a failed post, even while the user holds a modifier.
use freefall_client_core::backend::Input;
use freefall_client_core::plan::{Held, PlannedEvent};
use freefall_client_core::privacy::TargetBinding;
use freefall_client_core::protocol::Mode;

use crate::input::{self, Op};

pub trait Device {
    fn name(&self) -> &'static str;
    fn ready(&self, _held: &Held) -> Result<(), String> {
        Ok(())
    }
    fn send(&self, op: Op) -> Result<(), String>;
}

pub struct Drive<D> {
    device: D,
    held: Held,
}

impl<D: Device> Drive<D> {
    pub fn new(device: D) -> Self {
        Self {
            device,
            held: Held::default(),
        }
    }

    fn post_event(&mut self, event: &PlannedEvent) -> Result<(), String> {
        for op in input::ops(std::slice::from_ref(event))? {
            self.device.send(op)?;
        }
        self.held.apply(event);
        Ok(())
    }

    fn release(&mut self, back: bool) -> Result<Vec<String>, String> {
        let names = self.held.names();
        let events = if back {
            self.held.let_go_events()
        } else {
            self.held.release_events()
        };
        let mut failure = None;
        for event in events {
            if let Err(e) = self.post_event(&event) {
                failure = Some(e);
            }
        }
        failure.map_or(Ok(names), Err)
    }
}

impl<D: Device> Input for Drive<D> {
    fn name(&self) -> &'static str {
        self.device.name()
    }

    fn post(
        &mut self,
        events: &[PlannedEvent],
        mode: Mode,
        target: Option<TargetBinding>,
    ) -> Result<&'static str, String> {
        if mode != Mode::Drive || target.is_some() {
            return Err("Drive needs explicit full-screen control".into());
        }
        input::ops(events)?; // validate all keys before touching the first one
        self.device.ready(&self.held)?;
        for event in events {
            if let Err(err) = self.post_event(event) {
                let _ = self.let_go();
                return Err(err);
            }
        }
        Ok("hid-events")
    }

    fn held(&self) -> Vec<String> {
        self.held.names()
    }
    fn release_all(&mut self) -> Result<Vec<String>, String> {
        self.release(false)
    }
    fn let_go(&mut self) -> Result<Vec<String>, String> {
        self.release(true)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use freefall_client_core::lines::Button;
    use std::cell::RefCell;

    #[derive(Default)]
    struct TestDevice(RefCell<Vec<Op>>);
    impl Device for TestDevice {
        fn name(&self) -> &'static str {
            "fixture"
        }
        fn send(&self, op: Op) -> Result<(), String> {
            if op
                == (Op::Key {
                    keysym: 97,
                    press: true,
                })
            {
                return Err("failed".into());
            }
            self.0.borrow_mut().push(op);
            Ok(())
        }
    }

    #[test]
    fn failed_post_releases_keys_and_cancels_drag() {
        use PlannedEvent::*;
        let mut drive = Drive::new(TestDevice::default());
        let events = [
            KeyDown { key: "ctrl".into() },
            MouseMove { x: 1., y: 2. },
            MouseDown { button: Button::Left },
            MouseMove { x: 5., y: 6. },
        ];
        assert!(drive.post(&events, Mode::Guide, None).is_err());
        assert!(drive.device.0.borrow().is_empty());
        drive.post(&events, Mode::Drive, None).unwrap();
        assert_eq!(drive.held(), ["ctrl", "mouse_left"]);
        assert!(drive.post(&[KeyDown { key: "a".into() }], Mode::Drive, None).is_err());
        assert!(drive.held().is_empty());
        assert_eq!(
            &drive.device.0.borrow()[4..],
            &[
                Op::Motion { x: 1., y: 2. },
                Op::Button {
                    button: Button::Left,
                    press: false
                },
                Op::Key {
                    keysym: 0xffe3,
                    press: false
                }
            ]
        );
    }
}
